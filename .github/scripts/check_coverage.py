"""Check that every backend file has the minimum line coverage.

Every file needs at least `TARGET_PERCENT` line coverage. The check reads a `coverage.json`
report.
"""

import argparse
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

TARGET_PERCENT: Final = 90

FIX_ADD_TESTS: Final = """\
To fix, add tests for these files. If tests add no value for some lines, exclude them with
`# pragma: no cover` and explain why in the pull request."""


class CoverageCheckError(Exception):
    """The coverage report is missing or invalid."""


@dataclass(frozen=True)
class FileCoverage:
    """Line coverage of one file."""

    percent: float
    num_statements: int
    missing_lines: list[int]


def load_report(path: Path) -> dict[str, FileCoverage]:
    """Read the line coverage of each file from a `coverage.json` report."""
    if not path.is_file():
        raise CoverageCheckError(f"coverage report not found: {path}")
    try:
        files = json.loads(path.read_text(encoding="utf-8"))["files"]
        return {
            name: FileCoverage(
                percent=float(entry["summary"]["percent_covered"]),
                num_statements=int(entry["summary"]["num_statements"]),
                missing_lines=[int(line) for line in entry["missing_lines"]],
            )
            for name, entry in files.items()
        }
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise CoverageCheckError(f"invalid coverage report {path}: {error!r}") from error


def find_files_below_target(report: Mapping[str, FileCoverage]) -> list[str]:
    """Return the files below `TARGET_PERCENT`, sorted by path."""
    return sorted(name for name, coverage in report.items() if not _is_at_target(coverage=coverage))


def format_failure(report: Mapping[str, FileCoverage], names: Sequence[str]) -> str:
    """Describe the coverage of the given files and how to fix it."""
    lines = [_format_file(name=name, coverage=report[name]) for name in names]
    return "\n".join(lines) + "\n\n" + FIX_ADD_TESTS


def main(argv: Sequence[str] | None = None) -> int:
    """Run the coverage check. Return the exit code."""
    args = _parse_args(argv=argv)
    try:
        report = load_report(path=args.report)
    except CoverageCheckError as error:
        print(error, file=sys.stderr)
        return 1
    names = find_files_below_target(report=report)
    if names:
        print(format_failure(report=report, names=names))
        return 1
    return 0


def _is_at_target(coverage: FileCoverage) -> bool:
    # A file without statements has nothing to cover.
    return coverage.num_statements == 0 or coverage.percent >= TARGET_PERCENT


def _format_file(name: str, coverage: FileCoverage) -> str:
    # Round down so that 89.995% does not show as 90.00%.
    percent = math.floor(coverage.percent * 100) / 100
    text = f"{name}: {percent:.2f}% < {TARGET_PERCENT}%"
    if coverage.missing_lines:
        text += f" (missing lines {_format_ranges(lines=coverage.missing_lines)})"
    return text


def _format_ranges(lines: Sequence[int]) -> str:
    ranges: list[list[int]] = []
    for line in sorted(lines):
        if ranges and line == ranges[-1][1] + 1:
            ranges[-1][1] = line
        else:
            ranges.append([line, line])
    return ", ".join(str(start) if start == end else f"{start}-{end}" for start, end in ranges)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="Path of coverage.json.")
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(main())
