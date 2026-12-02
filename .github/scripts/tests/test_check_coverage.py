import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import check_coverage
from check_coverage import CoverageCheckError, FileCoverage, Violation


def test_find_violations__file_at_target_passes():
    report = {"a.py": _file(percent=90.0)}

    assert check_coverage.find_violations(report=report, floors={}) == []


def test_find_violations__just_below_target_fails():
    report = {"a.py": _file(percent=89.995)}

    violations = check_coverage.find_violations(report=report, floors={})

    assert len(violations) == 1
    assert violations[0].path == "a.py"
    assert violations[0].required == 90
    assert violations[0].reason == "below minimum"


@pytest.mark.parametrize("percent", [100.0, 0.0])
def test_find_violations__no_statements_passes(percent: float):
    report = {"a.py": _file(percent=percent, num_statements=0)}

    assert check_coverage.find_violations(report=report, floors={}) == []


def test_find_violations__allowlisted_file_at_floor_passes():
    report = {"a.py": _file(percent=62.0)}

    violations = check_coverage.find_violations(report=report, floors={"a.py": 60})

    assert violations == []


def test_find_violations__allowlisted_file_below_floor_fails():
    report = {"a.py": _file(percent=58.0)}

    violations = check_coverage.find_violations(report=report, floors={"a.py": 60})

    assert len(violations) == 1
    assert violations[0].required == 60
    assert violations[0].reason == "below minimum"


def test_find_violations__entry_missing_from_report():
    violations = check_coverage.find_violations(report={}, floors={"gone.py": 60})

    assert len(violations) == 1
    assert violations[0].path == "gone.py"
    assert violations[0].percent is None
    assert violations[0].missing_lines == []
    assert violations[0].reason == "allowlisted but not in the coverage report"


def test_find_violations__entry_at_target_is_not_a_violation():
    report = {"a.py": _file(percent=91.0)}

    assert check_coverage.find_violations(report=report, floors={"a.py": 60}) == []


def test_find_entries_at_target__reports_reached_entries_only():
    report = {"a.py": _file(percent=91.0), "b.py": _file(percent=58.0)}

    violations = check_coverage.find_entries_at_target(
        report=report, floors={"a.py": 60, "b.py": 60, "gone.py": 60}
    )

    assert [violation.path for violation in violations] == ["a.py"]
    assert violations[0].required == 60
    assert violations[0].reason == "reached 90%, remove it from the allowlist"


def test_find_violations__sorted_by_path():
    report = {"b.py": _file(percent=10.0), "a.py": _file(percent=10.0)}

    violations = check_coverage.find_violations(report=report, floors={"c.py": 60})

    assert [violation.path for violation in violations] == ["a.py", "b.py", "c.py"]


@pytest.mark.parametrize("floor", ['"65"', "65.5", "-5", "90", "true"])
def test_load_allowlist__rejects_invalid_floor(tmp_path: Path, floor: str):
    allowlist = tmp_path / "allowlist.toml"
    allowlist.write_text(f'[floors]\n"src/a.py" = {floor}\n')

    with pytest.raises(CoverageCheckError, match=r"src/a\.py"):
        check_coverage.load_allowlist(path=allowlist)


def test_load_allowlist__reads_floors(tmp_path: Path):
    allowlist = tmp_path / "allowlist.toml"
    allowlist.write_text('[floors]\n"src/a.py" = 65\n"src/b.py" = 0\n')

    assert check_coverage.load_allowlist(path=allowlist) == {"src/a.py": 65, "src/b.py": 0}


def test_load_allowlist__missing_floors_table(tmp_path: Path):
    allowlist = tmp_path / "allowlist.toml"
    allowlist.write_text("# no table\n")

    with pytest.raises(CoverageCheckError, match="floors"):
        check_coverage.load_allowlist(path=allowlist)


def test_load_allowlist__rejects_invalid_utf8(tmp_path: Path):
    allowlist = tmp_path / "allowlist.toml"
    allowlist.write_bytes(b'[floors]\n"\xff.py" = 60\n')

    with pytest.raises(CoverageCheckError, match="invalid allowlist"):
        check_coverage.load_allowlist(path=allowlist)


def test_format_failure__truncates_percent():
    violation = Violation(
        path="a.py", percent=89.995, required=90, reason="below minimum", missing_lines=[]
    )

    assert "89.99%" in check_coverage.format_failure(violations=[violation])


def test_format_failure__lists_file_coverage_minimum_missing_lines_and_fix():
    violation = Violation(
        path="a.py",
        percent=58.0,
        required=60,
        reason="below minimum",
        missing_lines=[12, 13, 14, 20],
    )

    output = check_coverage.format_failure(violations=[violation])

    assert "a.py" in output
    assert "58.00%" in output
    assert "60%" in output
    assert "12-14, 20" in output
    assert "add tests" in output
    assert "coverage_allowlist.toml" in output


def test_format_failure__only_reached_target_says_remove_entry():
    violation = Violation(
        path="a.py",
        percent=91.0,
        required=60,
        reason="reached 90%, remove it from the allowlist",
        missing_lines=[],
    )

    output = check_coverage.format_failure(violations=[violation])

    assert "Remove the entry from coverage_allowlist.toml." in output
    assert "add tests" not in output


def test_format_failure__only_not_in_report_says_rename_or_remove_entry():
    violation = Violation(
        path="a.py",
        percent=None,
        required=60,
        reason="allowlisted but not in the coverage report",
        missing_lines=[],
    )

    output = check_coverage.format_failure(violations=[violation])

    assert "Rename or remove the entry in coverage_allowlist.toml." in output
    assert "add tests" not in output


def test_format_failure__mixed_reasons_mention_renaming_entries():
    not_in_report = Violation(
        path="a.py",
        percent=None,
        required=60,
        reason="allowlisted but not in the coverage report",
        missing_lines=[],
    )
    below_minimum = Violation(
        path="b.py", percent=10.0, required=60, reason="below minimum", missing_lines=[]
    )

    output = check_coverage.format_failure(violations=[not_in_report, below_minimum])

    assert "add tests" in output
    assert "Rename or remove the entry of a file that is not in the coverage report." in output


def test_render_allowlist__rounds_down_to_5():
    report = {
        "a.py": _file(percent=67.9),
        "b.py": _file(percent=90.0),
        "c.py": _file(percent=4.0),
        "d.py": _file(percent=0.0, num_statements=0),
    }

    rendered = check_coverage.render_allowlist(report=report)

    assert tomllib.loads(rendered) == {"floors": {"a.py": 65, "c.py": 0}}


def test_render_allowlist__keeps_non_bmp_names_valid():
    report = {"src/caf\u00e9_\U0001f600.py": _file(percent=50.0)}

    rendered = check_coverage.render_allowlist(report=report)

    assert tomllib.loads(rendered) == {"floors": {"src/caf\u00e9_\U0001f600.py": 50}}


def test_main__passes(tmp_path: Path):
    report = _report(tmp_path=tmp_path, files={"a.py": (95.0, 10, [])})
    allowlist = _allowlist(tmp_path=tmp_path, entries="")

    assert check_coverage.main(argv=["--report", str(report), "--allowlist", str(allowlist)]) == 0


def test_main__fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    report = _report(tmp_path=tmp_path, files={"a.py": (50.0, 10, [1, 2])})
    allowlist = _allowlist(tmp_path=tmp_path, entries="")

    exit_code = check_coverage.main(argv=["--report", str(report), "--allowlist", str(allowlist)])

    assert exit_code == 1
    assert "a.py" in capsys.readouterr().out


def test_main__entry_at_target_fails(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    report = _report(tmp_path=tmp_path, files={"a.py": (91.0, 10, [])})
    allowlist = _allowlist(tmp_path=tmp_path, entries='"a.py" = 60\n')

    exit_code = check_coverage.main(argv=["--report", str(report), "--allowlist", str(allowlist)])

    assert exit_code == 1
    assert "reached 90%" in capsys.readouterr().out


def test_main__entry_at_target_allowed_with_flag(tmp_path: Path):
    report = _report(tmp_path=tmp_path, files={"a.py": (91.0, 10, [])})
    allowlist = _allowlist(tmp_path=tmp_path, entries='"a.py" = 60\n')

    exit_code = check_coverage.main(
        argv=[
            "--report",
            str(report),
            "--allowlist",
            str(allowlist),
            "--allow-entries-at-target",
        ]
    )

    assert exit_code == 0


def test_main__missing_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    allowlist = _allowlist(tmp_path=tmp_path, entries="")

    exit_code = check_coverage.main(
        argv=["--report", str(tmp_path / "nope.json"), "--allowlist", str(allowlist)]
    )

    assert exit_code == 1
    assert "coverage report not found" in capsys.readouterr().err


def test_main__write_allowlist_round_trips(tmp_path: Path):
    report = _report(tmp_path=tmp_path, files={"a.py": (67.9, 10, [1]), "b.py": (95.0, 10, [])})
    out = tmp_path / "out.toml"

    assert check_coverage.main(argv=["--report", str(report), "--write-allowlist", str(out)]) == 0
    assert check_coverage.main(argv=["--report", str(report), "--allowlist", str(out)]) == 0
    assert tomllib.loads(out.read_text()) == {"floors": {"a.py": 65}}


@pytest.mark.parametrize("files", ["[]", "null", '{"a.py": 5}'])
def test_load_report__malformed_files(tmp_path: Path, files: str):
    path = tmp_path / "coverage.json"
    path.write_text(f'{{"files": {files}}}')

    with pytest.raises(CoverageCheckError, match="invalid coverage report"):
        check_coverage.load_report(path=path)


def test_script__exits_with_error_code(tmp_path: Path):
    script = Path(check_coverage.__file__)
    allowlist = _allowlist(tmp_path=tmp_path, entries="")

    result = subprocess.run(
        [
            sys.executable,
            str(script),
            "--report",
            str(tmp_path / "nope.json"),
            "--allowlist",
            str(allowlist),
        ],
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


def _allowlist(tmp_path: Path, entries: str) -> Path:
    path = tmp_path / "allowlist.toml"
    path.write_text(f"[floors]\n{entries}")
    return path
