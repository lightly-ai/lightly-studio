"""Check that every backend file keeps its minimum line coverage.

Every file needs at least `TARGET_PERCENT` line coverage. A file listed in the allowlist
needs only the floor from the allowlist. The check reads a `coverage.json` report.
"""

import argparse
import json
import math
import sys
import tomllib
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
coverage_allowlist.toml and explain why in the pull request."""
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
        files = json.loads(path.read_text())["files"]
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
        content = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as error:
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
    report: dict[str, FileCoverage], floors: dict[str, int], allow_entries_at_target: bool
) -> list[Violation]:
    """Return the files that break the coverage rules, sorted by path."""
    violations = [
        violation
        for name, coverage in report.items()
        if (
            violation := _check_file(
                name=name,
                coverage=coverage,
                floor=floors.get(name),
                allow_entry_at_target=allow_entries_at_target,
            )
        )
    ]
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


def format_failure(violations: list[Violation]) -> str:
    """Describe the violations and how to fix them."""
    blocks = [_format_violation(violation=violation) for violation in violations]
    is_only_reached_target = all(
        violation.reason == REASON_REACHED_TARGET for violation in violations
    )
    fix = FIX_REMOVE_ENTRY if is_only_reached_target else FIX_ADD_TESTS
    return "\n".join(blocks) + "\n\n" + fix


def render_allowlist(report: dict[str, FileCoverage]) -> str:
    """Render an allowlist with a floor for every file below the target."""
    lines = [ALLOWLIST_HEADER, "[floors]"]
    for name in sorted(report):
        coverage = report[name]
        if _is_at_target(coverage=coverage):
            continue
        floor = int(coverage.percent // FLOOR_STEP * FLOOR_STEP)
        lines.append(f"{json.dumps(name)} = {floor}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Run the coverage check or write an allowlist. Return the exit code."""
    args = _parse_args(argv=argv)
    try:
        report = load_report(path=args.report)
        if args.write_allowlist is not None:
            args.write_allowlist.write_text(render_allowlist(report=report))
            return 0
        violations = find_violations(
            report=report,
            floors=load_allowlist(path=args.allowlist),
            allow_entries_at_target=args.allow_entries_at_target,
        )
    except CoverageCheckError as error:
        print(error, file=sys.stderr)
        return 1
    if violations:
        print(format_failure(violations=violations))
        return 1
    return 0


def _check_file(
    name: str, coverage: FileCoverage, floor: int | None, allow_entry_at_target: bool
) -> Violation | None:
    required = TARGET_PERCENT if floor is None else floor
    reason = None
    if not _is_at_target(coverage=coverage) and coverage.percent < required:
        reason = REASON_BELOW_MINIMUM
    elif floor is not None and _is_at_target(coverage=coverage) and not allow_entry_at_target:
        reason = REASON_REACHED_TARGET
    if reason is None:
        return None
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


def _format_ranges(lines: list[int]) -> str:
    ranges: list[list[int]] = []
    for line in sorted(lines):
        if ranges and line == ranges[-1][1] + 1:
            ranges[-1][1] = line
        else:
            ranges.append([line, line])
    return ", ".join(str(start) if start == end else f"{start}-{end}" for start, end in ranges)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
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
