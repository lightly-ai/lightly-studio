"""Check that every backend file keeps its minimum line coverage.

Every file needs at least `TARGET_PERCENT` line coverage. A file listed in the allowlist
needs only the floor from the allowlist. The check reads a `coverage.json` report.
"""

import argparse
import json
import math
import sys
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

TARGET_PERCENT: Final = 90
FLOOR_STEP: Final = 5

REASON_BELOW_MINIMUM: Final = "below minimum"
REASON_NOT_IN_REPORT: Final = "allowlisted but not in the coverage report"
REASON_REACHED_TARGET: Final = f"reached {TARGET_PERCENT}%, remove it from the allowlist"

ALLOWLIST_HEADER: Final = f"""\
# Files allowed below {TARGET_PERCENT}% line coverage, with the minimum each must keep.
# Lower a floor or add a file only with a reason in the pull request.
# Remove an entry once its file reaches {TARGET_PERCENT}%; CI fails until you do.
# Regenerate: python ../.github/scripts/check_coverage.py --report coverage.json \
--write-allowlist coverage_allowlist.toml
"""

FIX_ADD_TESTS: Final = """\
To fix, either add tests for these files, or add or lower the file's entry in
coverage_allowlist.toml and explain why in the pull request.
Rename or remove the entry of a file that is not in the coverage report."""
FIX_STALE_ENTRY: Final = """\
Rename or remove the entry in coverage_allowlist.toml. The file was possibly renamed or deleted."""
FIX_REMOVE_ENTRY: Final = "Remove the entry from coverage_allowlist.toml."


class CoverageCheckError(Exception):
    """An input file of the coverage check is missing or invalid."""


@dataclass(frozen=True)
class FileCoverage:
    """Line coverage of one file."""

    percent: float
    num_statements: int
    missing_lines: list[int]


@dataclass(frozen=True)
class Violation:
    """A file that breaks the coverage rules."""

    path: str
    percent: float | None
    required: int
    reason: str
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


def load_allowlist(path: Path) -> dict[str, int]:
    """Read the minimum coverage of each allowlisted file from the `[floors]` table."""
    if not path.is_file():
        raise CoverageCheckError(f"allowlist not found: {path}")
    try:
        content = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise CoverageCheckError(f"invalid allowlist {path}: {error}") from error
    floors = content.get("floors")
    if not isinstance(floors, dict):
        raise CoverageCheckError(f"allowlist {path} has no [floors] table")
    for name, floor in floors.items():
        # A bool is an int in Python, but it is not a valid floor.
        is_integer = isinstance(floor, int) and not isinstance(floor, bool)
        if not is_integer or not 0 <= floor < TARGET_PERCENT:
            raise CoverageCheckError(
                f"invalid floor of {name} in {path}: must be an integer from 0 to "
                f"{TARGET_PERCENT - 1}, got {floor!r}"
            )
    return dict(floors)


def find_violations(
    report: Mapping[str, FileCoverage], floors: Mapping[str, int]
) -> list[Violation]:
    """Return the files below their minimum and the entries not in the report, sorted by path."""
    violations = []
    for name, coverage in report.items():
        required = floors.get(name, TARGET_PERCENT)
        if not _is_at_target(coverage=coverage) and coverage.percent < required:
            violations.append(
                _file_violation(
                    name=name, coverage=coverage, required=required, reason=REASON_BELOW_MINIMUM
                )
            )
    violations.extend(
        Violation(
            path=name,
            percent=None,
            required=floor,
            reason=REASON_NOT_IN_REPORT,
            missing_lines=[],
        )
        for name, floor in floors.items()
        if name not in report
    )
    return sorted(violations, key=lambda violation: violation.path)


def find_entries_at_target(
    report: Mapping[str, FileCoverage], floors: Mapping[str, int]
) -> list[Violation]:
    """Return the allowlisted files that reached the target, sorted by path."""
    return [
        _file_violation(
            name=name, coverage=report[name], required=floor, reason=REASON_REACHED_TARGET
        )
        for name, floor in sorted(floors.items())
        if name in report and _is_at_target(coverage=report[name])
    ]


def format_failure(violations: Sequence[Violation]) -> str:
    """Describe the violations and how to fix them."""
    blocks = [_format_violation(violation=violation) for violation in violations]
    reasons = {violation.reason for violation in violations}
    if reasons == {REASON_REACHED_TARGET}:
        fix = FIX_REMOVE_ENTRY
    elif reasons == {REASON_NOT_IN_REPORT}:
        fix = FIX_STALE_ENTRY
    else:
        fix = FIX_ADD_TESTS
    return "\n".join(blocks) + "\n\n" + fix


def render_allowlist(report: Mapping[str, FileCoverage]) -> str:
    """Render an allowlist with a floor for every file below the target."""
    lines = [ALLOWLIST_HEADER, "[floors]"]
    for name in sorted(report):
        coverage = report[name]
        if _is_at_target(coverage=coverage):
            continue
        floor = int(coverage.percent // FLOOR_STEP * FLOOR_STEP)
        # json.dumps escapes a character outside the BMP as a surrogate pair, which TOML rejects.
        lines.append(f"{json.dumps(name, ensure_ascii=False)} = {floor}")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the coverage check or write an allowlist. Return the exit code."""
    args = _parse_args(argv=argv)
    try:
        report = load_report(path=args.report)
        if args.write_allowlist is not None:
            args.write_allowlist.write_text(render_allowlist(report=report), encoding="utf-8")
            return 0
        floors = load_allowlist(path=args.allowlist)
        violations = find_violations(report=report, floors=floors)
        if not args.allow_entries_at_target:
            violations += find_entries_at_target(report=report, floors=floors)
            violations.sort(key=lambda violation: violation.path)
    except CoverageCheckError as error:
        print(error, file=sys.stderr)
        return 1
    if violations:
        print(format_failure(violations=violations))
        return 1
    return 0


def _file_violation(name: str, coverage: FileCoverage, required: int, reason: str) -> Violation:
    return Violation(
        path=name,
        percent=coverage.percent,
        required=required,
        reason=reason,
        missing_lines=coverage.missing_lines,
    )


def _is_at_target(coverage: FileCoverage) -> bool:
    # A file without statements has nothing to cover.
    return coverage.num_statements == 0 or coverage.percent >= TARGET_PERCENT


def _format_violation(violation: Violation) -> str:
    if violation.percent is None:
        return f"{violation.path}: {violation.reason}"
    percent = math.floor(violation.percent * 100) / 100
    if violation.reason == REASON_REACHED_TARGET:
        return f"{violation.path}: {percent:.2f}% ({violation.reason})"
    text = f"{violation.path}: {percent:.2f}% < {violation.required}%"
    if violation.missing_lines:
        text += f" (missing lines {_format_ranges(lines=violation.missing_lines)})"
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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--allowlist", type=Path, help="Check the report against this allowlist.")
    mode.add_argument(
        "--write-allowlist", type=Path, help="Write an allowlist for the files below the target."
    )
    parser.add_argument(
        "--allow-entries-at-target",
        action="store_true",
        help="Do not fail for an allowlisted file that reached the target.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    sys.exit(main())
