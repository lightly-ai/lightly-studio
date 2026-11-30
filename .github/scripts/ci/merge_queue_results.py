"""Report checks that the merge queue ran successfully for a commit on main."""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from typing import Any

_API_TIMEOUT_SECONDS = 15
_BACKEND_TEST = "Run Tests for LightlyStudio"
_STATIC_AND_TESTS = ("Static checks", "Tests")
_PLAYWRIGHT = ("Run end-to-end tests for indexed dataset",)
_REQUIRED_STEPS: dict[str, dict[str, tuple[str, ...]]] = {
    "unit_test.yml": {
        "Backend (3.11, DuckDB)": (_BACKEND_TEST, "Build Python package"),
        "Backend (3.15, DuckDB)": (_BACKEND_TEST,),
        "Backend (3.15, Postgres)": (_BACKEND_TEST, "Check Alembic migrations"),
        "Frontend Tests": ("Run Tests for lightly_studio_view",),
        "check-typescript / Static Checks Typescript": ("Make static checks",),
        "Static Checks Python": ("Run checks for LightlyStudio",),
        "Build Docs": ("Build docs",),
        "Static Checks + Tests Fast Track": _STATIC_AND_TESTS,
        "Static Checks + Tests Release Tooling": _STATIC_AND_TESTS,
        "Static Checks + Tests LightlyStudio Serve (3.11)": _STATIC_AND_TESTS,
        "Static Checks + Tests LightlyStudio Serve (3.15)": _STATIC_AND_TESTS,
    },
    "end2end_test.yml": {
        f"End2End Test ({row})": _PLAYWRIGHT
        for row in (
            "General Postgres 1 of 3",
            "General Postgres 2 of 3",
            "General Postgres 3 of 3",
            "Videos Postgres",
            "Groups",
        )
    },
}


class QueueLookupError(ValueError):
    """The queue evidence is missing or ambiguous."""


def report(repository: str, workflow: str, sha: str) -> str:
    """Build the Actions summary for the latest matching run and attempt."""
    lines = [f"## Merge queue results for `{sha}`", ""]
    actions = f"repos/{repository}/actions"
    try:
        runs = _list_records(
            endpoint=f"{actions}/workflows/{workflow}/runs?event=merge_group&head_sha={sha}",
            field="workflow_runs",
        )
        run = _latest_run(runs=runs, repository=repository, workflow=workflow, sha=sha)
        run_id, attempt = run["id"], run["run_attempt"]
        link = f"https://github.com/{repository}/actions/runs/{run_id}/attempts/{attempt}"
        lines.append(f"Source: [run {run_id}, attempt {attempt}]({link})")
        if run["status"] != "completed" or run["conclusion"] != "success":
            raise QueueLookupError("The latest queue run has not completed successfully.")
        current = _attempt_jobs(actions=actions, run=run)
        rows = [
            (name, _job_result(jobs=current, name=name, required=steps))
            for name, steps in _REQUIRED_STEPS[workflow].items()
        ]
        lines.extend(["", "| Check | Queue evidence |", "| --- | --- |"])
        lines.extend(f"| {name} | {result} |" for name, result in rows)
    except QueueLookupError as exc:
        lines.extend(["", f"No reusable results. {exc}"])
    except (OSError, subprocess.SubprocessError):
        lines.extend(["", "No reusable results. The GitHub API request failed or timed out."])
    except (ValueError, KeyError, TypeError):
        lines.extend(["", "No reusable results. GitHub returned an incomplete response."])
    return "\n".join(lines)


def _list_records(endpoint: str, field: str) -> list[dict[str, Any]]:
    separator = "&" if "?" in endpoint else "?"
    output = subprocess.run(
        ["gh", "api", "--paginate", endpoint + separator + "per_page=100", "--jq", "tojson"],
        capture_output=True,
        text=True,
        check=True,
        timeout=_API_TIMEOUT_SECONDS,
    ).stdout
    pages = [json.loads(line) for line in output.splitlines()]
    records: list[dict[str, Any]] = [record for page in pages for record in page[field]]
    if not pages or any(page["total_count"] != len(records) for page in pages):
        raise QueueLookupError("GitHub returned an incomplete listing.")
    if len({record["id"] for record in records}) != len(records):
        raise QueueLookupError("GitHub returned duplicate records.")
    return records


def _latest_run(
    runs: Sequence[dict[str, Any]], repository: str, workflow: str, sha: str
) -> dict[str, Any]:
    matching = [
        run
        for run in runs
        if run["repository"]["full_name"] == repository
        and run["head_repository"]["full_name"] == repository
        and run["event"] == "merge_group"
        and run["head_sha"] == sha
        and run["path"] == f".github/workflows/{workflow}"
        and isinstance(run["head_branch"], str)
        and run["head_branch"].startswith("gh-readonly-queue/main/")
    ]
    if not matching:
        raise QueueLookupError("No matching merge queue run for main.")
    latest_number = max(run["run_number"] for run in matching)
    latest = [run for run in matching if run["run_number"] == latest_number]
    if len(latest) != 1 or len({run["head_branch"] for run in matching}) != 1:
        raise QueueLookupError("Multiple queue runs match ambiguously.")
    return latest[0]


def _attempt_jobs(actions: str, run: dict[str, Any]) -> list[dict[str, Any]]:
    run_id, attempt = run["id"], run["run_attempt"]
    jobs = _list_records(endpoint=f"{actions}/runs/{run_id}/attempts/{attempt}/jobs", field="jobs")
    if any(job["run_id"] != run_id or job["head_sha"] != run["head_sha"] for job in jobs):
        raise QueueLookupError("GitHub returned jobs from a different run or commit.")
    return [job for job in jobs if job["run_attempt"] == attempt]


def _job_result(jobs: Sequence[dict[str, Any]], name: str, required: Sequence[str]) -> str:
    matches = [job for job in jobs if job["name"] == name]
    if not matches:
        return "Absent from this attempt"
    if len(matches) != 1:
        raise QueueLookupError("More than one job matches the same check.")
    job = matches[0]
    if job["conclusion"] == "skipped":
        return "Job skipped"
    if job["status"] != "completed" or job["conclusion"] != "success":
        return "Job did not pass"
    return _step_result(steps=job["steps"], required=required)


def _step_result(steps: Sequence[dict[str, Any]], required: Sequence[str]) -> str:
    for step_name in required:
        matches = [step for step in steps if step["name"] == step_name]
        if len(matches) != 1:
            return f"Missing or ambiguous step: {step_name}"
        if matches[0]["conclusion"] == "skipped":
            return f"Step skipped: {step_name}"
        if matches[0]["status"] != "completed" or matches[0]["conclusion"] != "success":
            return f"Step did not pass: {step_name}"
    return "Verified"


if __name__ == "__main__":
    print(
        report(
            repository=os.environ["GITHUB_REPOSITORY"],
            workflow=sys.argv[1],
            sha=os.environ["GITHUB_SHA"],
        )
    )
