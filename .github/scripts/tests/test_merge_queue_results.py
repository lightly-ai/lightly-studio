import json
import subprocess

import pytest

from ci import merge_queue_results

REPOSITORY = "lightly-ai/lightly-studio"
SHA = "a" * 40
UNIT = "unit_test.yml"
E2E = "end2end_test.yml"
PLAYWRIGHT = "Run end-to-end tests for indexed dataset"
RUN = {
    "id": 21,
    "run_number": 10,
    "run_attempt": 2,
    "repository": {"full_name": REPOSITORY},
    "head_repository": {"full_name": REPOSITORY},
    "event": "merge_group",
    "head_sha": SHA,
    "head_branch": "gh-readonly-queue/main/pr-123-base",
    "path": ".github/workflows/unit_test.yml",
    "status": "completed",
    "conclusion": "success",
}


def test_report__current_attempt_and_paginated_jobs(monkeypatch):
    first_page = [
        _job(1, "Backend (3.11, DuckDB)", ["Build Python package", "Run Tests for LightlyStudio"])
    ]
    second_page = [
        _job(2, "Build Docs", ["Build docs"]),
        _job(3, "Frontend Tests", ["Run Tests for lightly_studio_view"]) | {"run_attempt": 1},
    ]
    calls = _mock_github(
        monkeypatch,
        [
            [{"total_count": 2, "workflow_runs": [RUN, RUN | {"id": 19, "run_number": 9}]}],
            [{"total_count": 3, "jobs": first_page}, {"total_count": 3, "jobs": second_page}],
        ],
    )
    summary = merge_queue_results.report(repository=REPOSITORY, workflow=UNIT, sha=SHA)
    assert calls == [
        f"repos/{REPOSITORY}/actions/workflows/{UNIT}/runs?event=merge_group&head_sha={SHA}&per_page=100",
        f"repos/{REPOSITORY}/actions/runs/21/attempts/2/jobs?per_page=100",
    ]
    assert SHA in summary
    assert "/runs/21/attempts/2)" in summary
    assert "| Backend (3.11, DuckDB) | Verified |" in summary
    assert "| Build Docs | Verified |" in summary
    assert "| Frontend Tests | Absent from this attempt |" in summary
    assert summary.count("| Verified |") == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"event": "pull_request"},
        {"head_sha": "b" * 40},
        {"head_branch": "gh-readonly-queue/main-fix/pr-1"},
        {"path": ".github/workflows/end2end_test.yml"},
        {"repository": {"full_name": "other/repo"}},
        {"head_repository": {"full_name": "other/repo"}},
    ],
)
def test_report__wrong_source(monkeypatch, overrides):
    _mock_github(monkeypatch, [[{"total_count": 1, "workflow_runs": [RUN | overrides]}]])
    summary = merge_queue_results.report(repository=REPOSITORY, workflow=UNIT, sha=SHA)
    assert "No matching merge queue run" in summary


@pytest.mark.parametrize(
    ("newer", "reason"),
    [
        (
            {"id": 22, "run_number": 11, "status": "in_progress", "conclusion": None},
            "not completed successfully",
        ),
        ({"id": 22, "run_number": 11, "conclusion": "failure"}, "not completed successfully"),
        ({"id": 22, "head_branch": "gh-readonly-queue/main/pr-2"}, "ambiguously"),
    ],
)
def test_report__does_not_use_older_success(monkeypatch, newer, reason):
    _mock_github(monkeypatch, [[{"total_count": 2, "workflow_runs": [RUN, RUN | newer]}]])
    assert reason in merge_queue_results.report(repository=REPOSITORY, workflow=UNIT, sha=SHA)


def test_report__e2e_requires_a_successful_playwright_step(monkeypatch):
    name = "End2End Test (Groups)"
    skipped = _job(1, name, [PLAYWRIGHT])
    skipped["steps"][0]["conclusion"] = "skipped"
    jobs = [
        skipped,
        _job(2, "End2End Test (General Postgres 1 of 3)", [PLAYWRIGHT]),
        _job(3, "End2End Test (Videos Postgres)", ["Renamed Playwright step"]),
        _job(4, "End2End Test (Remote Embedder)", [PLAYWRIGHT]),
    ]
    _mock_github(
        monkeypatch,
        [
            [{"total_count": 1, "workflow_runs": [RUN | {"path": f".github/workflows/{E2E}"}]}],
            [{"total_count": len(jobs), "jobs": jobs}],
        ],
    )
    summary = merge_queue_results.report(repository=REPOSITORY, workflow=E2E, sha=SHA)
    assert f"| {name} | Step skipped: {PLAYWRIGHT} |" in summary
    assert "| End2End Test (General Postgres 1 of 3) | Verified |" in summary
    assert "Missing or ambiguous step" in summary
    assert "Remote Embedder" not in summary
    assert summary.count("| Verified |") == 1


@pytest.mark.parametrize(
    ("job", "required"),
    [
        ("Backend (3.11, DuckDB)", "Build Python package"),
        ("Backend (3.15, Postgres)", "Check Alembic migrations"),
    ],
)
def test_report__backend_requires_its_matrix_checks(monkeypatch, job, required):
    row = _job(1, job, ["Run Tests for LightlyStudio", required])
    row["steps"][1]["conclusion"] = "failure"
    _mock_github(
        monkeypatch,
        [[{"total_count": 1, "workflow_runs": [RUN]}], [{"total_count": 1, "jobs": [row]}]],
    )
    summary = merge_queue_results.report(repository=REPOSITORY, workflow=UNIT, sha=SHA)
    assert required in summary
    assert "| Verified |" not in summary


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        ([{"total_count": 2, "jobs": [{"id": 1}]}], "incomplete listing"),
        (subprocess.CalledProcessError(1, "gh api"), "failed or timed out"),
        (subprocess.TimeoutExpired("gh api", timeout=15), "failed or timed out"),
    ],
)
def test_report__unavailable_jobs(monkeypatch, response, reason):
    _mock_github(monkeypatch, [[{"total_count": 1, "workflow_runs": [RUN]}], response])
    summary = merge_queue_results.report(repository=REPOSITORY, workflow=UNIT, sha=SHA)
    assert "No reusable results" in summary
    assert reason in summary
    assert "| Verified |" not in summary


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"id": 2}, "More than one job"),
        ({"id": 2, "run_id": 99}, "different run or commit"),
        ({"id": 2, "head_sha": "b" * 40}, "different run or commit"),
        ({}, "duplicate records"),
    ],
)
def test_report__untrustworthy_jobs_discard_the_whole_table(monkeypatch, overrides, reason):
    row = _job(1, "Build Docs", ["Build docs"])
    _mock_github(
        monkeypatch,
        [
            [{"total_count": 1, "workflow_runs": [RUN]}],
            [{"total_count": 2, "jobs": [row, row | overrides]}],
        ],
    )
    summary = merge_queue_results.report(repository=REPOSITORY, workflow=UNIT, sha=SHA)
    assert reason in summary
    assert "| Verified |" not in summary


def _job(job_id, name, steps):
    return {
        "id": job_id,
        "run_id": 21,
        "run_attempt": 2,
        "head_sha": SHA,
        "name": name,
        "status": "completed",
        "conclusion": "success",
        "steps": [{"name": step, "status": "completed", "conclusion": "success"} for step in steps],
    }


def _mock_github(monkeypatch, responses):
    calls = []
    replies = iter(responses)

    def run(args, *, check, capture_output, text, timeout):
        assert args[:3] == ["gh", "api", "--paginate"]
        assert args[4:] == ["--jq", "tojson"]
        assert check
        assert capture_output
        assert text
        assert timeout > 0
        calls.append(args[3])
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return subprocess.CompletedProcess(args, 0, stdout="\n".join(map(json.dumps, reply)))

    monkeypatch.setattr(subprocess, "run", run)
    return calls
