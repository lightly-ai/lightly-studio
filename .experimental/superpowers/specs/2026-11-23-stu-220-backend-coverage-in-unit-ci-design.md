# Design: backend complexity and coverage checks in Unit Test CI

Linear: STU-220. Source: https://linear.app/lightly/document/design-backend-complexity-and-coverage-checks-in-unit-test-ci-2d6d3cb8b04f

## Why

The backend complexity and coverage checks live in Fast Track. There they only decide whether the bot approves a pull request. We move them to Unit Test CI, so they apply to every pull request and block merging.

The coverage rule also changes: from "90% of the lines a pull request adds" to "90% of each file", with no dependency on the diff.

## Goals

* Complexity is checked once, in `make static-checks`.
* CI fails when a backend file is below 90% line coverage. Files on an allowlist must instead stay at or above their own floor.
* The check runs on every Postgres suite in CI (pull requests and the merge queue) and on `lightly_studio_serve`. DuckDB runs collect no coverage, so they cannot fail on it.
* Everything passes on day one.

**Non-goals:** changes to the frontend guardrails or `diff-size` (they stay in Fast Track); checking only the lines a pull request adds; a total coverage threshold; branch coverage.

**Anti-goals:**

* Local `make test` and `make test-postgres` get slower or start failing on coverage.
* A pull request that moves code is blocked with no way out. Lowering a floor must be possible, as an allowlist edit the reviewer sees.
* Extra CI jobs on pull requests. We use free runners only, and pull requests run one backend suite (Postgres, Python 3.11).

## Current state

* **Complexity is already enforced.** `ruff.toml` selects `C90` with `max-complexity = 10`, and `make static-checks` lints every file. The guardrail runs the same rule on changed files only, with the same `noqa` comments, so it adds nothing. Removing it is enough.
* **Coverage guardrail.** Runs the full DuckDB suite with coverage and requires 90% of added lines per changed file, for both `lightly_studio` and `lightly_studio_serve`.
* **Unit Test CI.** Pull requests run Postgres on 3.11. The merge queue runs DuckDB on 3.11, Postgres on 3.15, and DuckDB on 3.15. Filtered pushes to `main` run DuckDB on 3.11 and Postgres on 3.15. The nightly run covers all four combinations. `lightly_studio_serve` runs on 3.11 and 3.15. `CI Success Check` is the only required check, and a failed coverage step fails it like a failing test.

## Coverage today

Measured locally on 2026-11-23, full suite, line coverage, without `migrations/`, `vendor/` and `scripts/`:

| Suite | Total | Files below 90% |
| -- | -- | -- |
| `lightly_studio`, DuckDB | 95.09% | 44 |
| `lightly_studio`, Postgres | 96.68% | 39 |
| `lightly_studio_serve` | 98% | 0 |

Postgres covers almost everything DuckDB does. Only 8 lines are covered by DuckDB alone. The reverse is not true: features that exist only on Postgres have `postgres_only` tests, so on DuckDB they look uncovered (for example `deep_copy.py`: 26% on DuckDB, 100% on Postgres).

These numbers predate later changes (for example the HTTP transport tests). The builder measures again when generating the allowlists.

## Approaches

* **Per-file check on Postgres only, with one allowlist.** Postgres covers everything DuckDB does except 8 lines, and it also covers the Postgres-only features. Untested DuckDB-only branches still show up: Postgres never runs them, so they count as uncovered. Failures appear on the pull request itself, which runs Postgres. No extra jobs.
  * Alternatives considered:
    * Per-file check on both databases, with one allowlist per database. The only extra catch is a test that silently stops running on DuckDB. The cost: DuckDB failures first appear in the merge queue, every Postgres-only feature needs a DuckDB allowlist edit (so reviewers learn to wave floor drops through), and a second list of about 44 entries.
    * Per-file check on Postgres, plus a total threshold on every run. Every Postgres-only feature lowers DuckDB's total, so a tight DuckDB threshold keeps failing in the merge queue, and a loose one catches little.
    * Combine coverage from both databases on each pull request. Most accurate, but adds a DuckDB run (about 3 minutes) to every pull request, for 8 lines of accuracy.
* **Per-file tool: our own short script over `coverage.json`.** About 40 lines, no new dependency, our choice of output.
  * Alternatives considered:
    * pytest-cov's `--cov-fail-under`. Checks only the total.
    * The `coverage-threshold` package. It has per-file minimums and per-path overrides, but one maintainer, about 17 stars, last release May 2025, tested up to Python 3.13, and undocumented fallback rule and failure output.

## Design

### Running coverage

* `lightly_studio`: a new `test-postgres-coverage` target runs the Postgres suite with coverage, then the per-file check. CI uses it for every Postgres matrix entry (3.11 on pull requests and nightly, 3.15 in the merge queue, on `main` and nightly). DuckDB entries keep `make test`. The DuckDB `test-coverage` target existed only for the guardrail, so it is removed (our call).
* `lightly_studio_serve`: the existing `test-coverage` target adds the per-file check, and CI uses it on 3.11 and 3.15.
* `make test` and `make test-postgres` stay unchanged, so local runs stay fast (our call).
* One allowlist per package serves both Python versions.
* `[tool.coverage.run] omit` drops `migrations/`, `vendor/`, `scripts/` and `examples/`. Migrations are generated code, and the guardrail skipped them too. `examples/` is never measured anyway (no `__init__.py`); listing it makes that explicit (our call).

### Per-file check

A standard-library script in `.github/scripts/`, shared by both packages (our call). Its tests go in `.github/scripts/tests/`, which the existing `check-release-tooling` job already runs. It reads `coverage.json` and one allowlist, and exits 1 on any of these:

* A file is below its floor, or below 90% if it is not on the allowlist. Files with no statements pass.
* An allowlist entry names a file that is not in the report, for example after a rename.
* An allowlisted file has reached 90%. The entry must be removed, so the list shrinks as coverage improves (our call). Floors below 90% are not raised automatically. This rule runs only on Python 3.11 (pull requests and nightly). With one allowlist for both versions, a file at 89% on 3.11 and 91% on 3.15 would otherwise fail one run whatever the list says.

On failure, it prints each file with its coverage, the required minimum and the missing lines, then how to fix it: add tests, or add or lower the allowlist entry.

### Allowlists

* One file per package, mapping a path to a floor in percent.
* Floors start at today's coverage (Postgres for `lightly_studio`), rounded down to the nearest 5% (67% becomes 65), so small edits do not trip them.
* `lightly_studio` starts with about 39 files, `lightly_studio_serve` with none.
* Lowering a floor or adding a file is an edit in the pull request, visible to the reviewer.

### Fast Track cleanup

Remove the backend guardrails (`fast_track/src/guardrails/backend/`), their tests and registry entries, the backend test steps and env vars in the guardrails workflow, the backend half of the root `make fasttrack-check`, and every description of them (Fast Track README, Makefile and `.gitignore` comments). The frontend guardrails still need the Python setup and the schema export, and `frontend/coverage` still uses `shared/full-suite-coverage.ts`. The `pull-requests` skill does not mention the backend guardrails and needs no change.

## Risks

* **Coverage slows the Postgres suite by about 25%.** Measured locally on Python 3.11: 158s without coverage, 198s with line coverage. Branch coverage measured the same. The pull request job gets about that much slower; the rest of the job (setup, install) is unchanged.
* **A test that silently stops running on DuckDB goes unnoticed**, for example one wrongly marked `postgres_only`. If this becomes a real concern, a direct check fits better than coverage, such as failing when the number of skipped DuckDB tests goes up.
* Python 3.15 may measure slightly differently from 3.11. The first merge-queue run shows it; if needed, lower a floor. A file at 90% or more on 3.11 but below 90% on 3.15 cannot be fixed with the allowlist: 3.11 rejects the entry, and 3.15 fails without it. Only code that runs on one Python version causes this. Exclude such code with `# pragma: no cover`, or add tests that cover it on both versions.
* Local Postgres runs on macOS failed with testcontainers' Ryuk and passed with `TESTCONTAINERS_RYUK_DISABLED=true`. CI is not affected.

## Left to the builder

* The allowlist format and how to generate its first versions.
* How the CI log shows failures.
* How to split the work into pull requests.
