import json
import subprocess
import sys
from pathlib import Path

import pytest

import check_coverage
from check_coverage import CoverageCheckError, FileCoverage


@pytest.mark.parametrize("files", ["[]", "null", '{"a.py": 5}'])
def test_load_report__malformed_files(tmp_path: Path, files: str):
    path = tmp_path / "coverage.json"
    path.write_text(f'{{"files": {files}}}')

    with pytest.raises(CoverageCheckError, match="invalid coverage report"):
        check_coverage.load_report(path=path)


def test_find_files_below_target__file_at_target_passes():
    report = {"a.py": _file(percent=90.0)}

    assert check_coverage.find_files_below_target(report=report) == []


def test_find_files_below_target__just_below_target_fails():
    report = {"a.py": _file(percent=89.995)}

    assert check_coverage.find_files_below_target(report=report) == ["a.py"]


@pytest.mark.parametrize("percent", [100.0, 0.0])
def test_find_files_below_target__no_statements_passes(percent: float):
    report = {"a.py": _file(percent=percent, num_statements=0)}

    assert check_coverage.find_files_below_target(report=report) == []


def test_find_files_below_target__sorted_by_path():
    report = {"b.py": _file(percent=10.0), "c.py": _file(percent=95.0), "a.py": _file(percent=10.0)}

    assert check_coverage.find_files_below_target(report=report) == ["a.py", "b.py"]


def test_format_failure__truncates_percent():
    report = {"a.py": _file(percent=89.995)}

    assert "89.99%" in check_coverage.format_failure(report=report, names=["a.py"])


def test_format_failure__lists_file_coverage_target_missing_lines_and_fix():
    report = {"a.py": FileCoverage(percent=58.0, num_statements=10, missing_lines=[12, 13, 14, 20])}

    output = check_coverage.format_failure(report=report, names=["a.py"])

    assert "a.py: 58.00% < 90% (missing lines 12-14, 20)" in output
    assert "add tests" in output
    assert "# pragma: no cover" in output


def test_main__passes(tmp_path: Path):
    report = _report(tmp_path=tmp_path, files={"a.py": (95.0, 10, [])})

    assert check_coverage.main(argv=["--report", str(report)]) == 0


def test_main__fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    report = _report(tmp_path=tmp_path, files={"a.py": (50.0, 10, [1, 2])})

    exit_code = check_coverage.main(argv=["--report", str(report)])

    assert exit_code == 1
    assert "a.py" in capsys.readouterr().out


def test_main__missing_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    exit_code = check_coverage.main(argv=["--report", str(tmp_path / "nope.json")])

    assert exit_code == 1
    assert "coverage report not found" in capsys.readouterr().err


def test_script__exits_with_error_code(tmp_path: Path):
    script = Path(check_coverage.__file__)

    result = subprocess.run(
        [sys.executable, str(script), "--report", str(tmp_path / "nope.json")],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "coverage report not found" in result.stderr


def _file(percent: float, num_statements: int = 10) -> FileCoverage:
    return FileCoverage(percent=percent, num_statements=num_statements, missing_lines=[])


def _report(tmp_path: Path, files: dict[str, tuple[float, int, list[int]]]) -> Path:
    path = tmp_path / "coverage.json"
    content = {
        "files": {
            name: {
                "summary": {"percent_covered": percent, "num_statements": statements},
                "missing_lines": missing,
            }
            for name, (percent, statements, missing) in files.items()
        }
    }
    path.write_text(json.dumps(content))
    return path
