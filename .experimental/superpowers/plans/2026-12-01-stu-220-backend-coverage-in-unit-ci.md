# Backend Coverage in Unit Test CI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Unit Test CI fails when a backend file is below 90% line coverage (or below its allowlisted floor), and the backend guardrails leave Fast Track.

**Architecture:** A standard-library script `.github/scripts/check_coverage.py` reads a `coverage.json` and a per-package TOML allowlist and exits 1 on violations. `lightly_studio` gets a `test-postgres-coverage` target, `lightly_studio_serve`'s `test-coverage` gains the check, and `unit_test.yml` calls both. Then the Fast Track backend guardrails and the DuckDB `test-coverage` target are removed.

**Tech Stack:** Python 3.11 stdlib (`tomllib`, `json`, `argparse`), coverage.py via pytest-cov, GNU make, GitHub Actions, TypeScript (Fast Track removal only).

**Spec:** `.experimental/superpowers/specs/2026-11-23-stu-220-backend-coverage-in-unit-ci-design.md`

## Global Constraints

- Target: 90% line coverage per file. No branch coverage, no total threshold, no diff-based check.
- Floors start at today's coverage (Postgres for `lightly_studio`), rounded down to the nearest 5 (67 → 65).
- Files with no statements pass.
- The "allowlisted file reached 90% → remove the entry" rule runs only on Python 3.11.
- `make test` and `make test-postgres` stay unchanged.
- No new CI jobs on pull requests. DuckDB matrix entries keep `make test`.
- `[tool.coverage.run] omit` for `lightly_studio`: `migrations/`, `vendor/`, `scripts/`, `examples/`.
- The script has no third-party dependency.
- Everything passes on day one.
- Python in `.github/scripts` follows its own `pyproject.toml` (ruff `select` incl. `D`, `PL`; mypy strict). Load `python-guide` and `clean-code` skills before editing `.py`.

## Review Focus

1. **Allowlist path does not match the report key** (e.g. `lightly_studio/src/...` vs `src/...`). Expected: the entry fails as "not in the report", not silently ignored. → Task 1 `test_find_violations__entry_missing_from_report`; Task 2 Step 6 verifies real keys.
2. **Malformed allowlist** (floor is a string, a float, below 0, or ≥ 90). Expected: exit 1 with the file and entry named, not a traceback. → Task 1 `test_load_allowlist__rejects_invalid_floor`.
3. **Missing `coverage.json`** (tests never wrote it). Expected: exit 1 with "coverage report not found: <path>". → Task 1 `test_main__missing_report`.
4. **Coverage just under the target** (89.995%). Expected: the comparison uses the raw float, and the output truncates (not rounds) to two decimals, so it prints "89.99%", never a confusing "90.0% < 90%". → Task 1 `test_find_violations__just_below_target_fails`.
5. **Python 3.15 runs where an allowlisted file reaches 90%.** Expected: passes (the prune rule is off), still fails below the floor. → Task 1 `test_find_violations__entry_at_target_allowed_when_flag_set`; Task 2 Step 4 wires the flag.

---

## File Structure

- Create `.github/scripts/check_coverage.py` — the per-file check and allowlist generator.
- Create `.github/scripts/tests/test_check_coverage.py`.
- Modify `.github/scripts/Makefile` — mypy also checks `check_coverage.py`.
- Create `lightly_studio/coverage_allowlist.toml`, `lightly_studio_serve/coverage_allowlist.toml`.
- Modify `lightly_studio/Makefile`, `lightly_studio_serve/Makefile`, `lightly_studio/pyproject.toml`.
- Modify `.github/workflows/unit_test.yml`.
- Task 3 removes: `fast_track/src/guardrails/backend/`, registry entries, backend steps in `.github/workflows/fast_track_guardrails.yml`, backend half of root `Makefile` `fasttrack-check`, `lightly_studio` `test-coverage` target, and their docs.

## PR Overview

Four stacked PRs on Linear STU-220. Every branch uses Linear's prefix `michal-stu-220-`.

| PR | Branch | Base | Title | Content |
| -- | -- | -- | -- | -- |
| 1 [#3714](https://github.com/lightly-ai/lightly-studio/pull/3714) | `michal-stu-220-coverage-design-and-plan` | `main` | `docs: add the design and plan for backend coverage in Unit Test CI` | This spec and plan only |
| 2a [#3712](https://github.com/lightly-ai/lightly-studio/pull/3712) | `michal-stu-220-coverage-check-script` | PR 1 branch | `ci: add a per-file coverage check script` | Task 1 |
| 2b [#3713](https://github.com/lightly-ai/lightly-studio/pull/3713) | `michal-stu-220-backend-coverage-in-unit-ci` | PR 2a branch | `ci: fail Unit Test CI on backend files below 90% coverage` | Task 2 |
| 3 [#3715](https://github.com/lightly-ai/lightly-studio/pull/3715) | `michal-stu-220-remove-backend-guardrails` | PR 2b branch | `ci: remove the backend guardrails from Fast Track` | Task 3 |

- **PR 1:** before Task 1, create the branch from `main`, commit `.experimental/superpowers/specs/2026-11-23-stu-220-backend-coverage-in-unit-ci-design.md` and this plan (`docs: add the design and plan for backend coverage in Unit Test CI`), and open the PR.
- **PR 2a and 2b:** Tasks 1 and 2 together were 316 non-test lines (Fast Track limit: 215), so Task 1 has its own PR. PR 2a is about 240 lines, still above the limit, because the script is one unit. Check each with `cd fast_track && GUARDRAILS=diff-size make run-guardrails BASE_REF=origin/<parent branch>`.
- **PR 3:** diff-size check with `BASE_REF=origin/michal-stu-220-backend-coverage-in-unit-ci` (36 lines). It must merge after PR 2b: the guardrails workflow calls `lightly_studio`'s `test-coverage` until then. Merge it soon after PR 2b: in between, Fast Track can fail a PR that changes a file under `scripts/`, because PR 2b omits `scripts/` from coverage and the guardrail does not.
- No PR needs a changelog entry; all changes are CI-internal. Use the same reviewer for all four.

---

### Task 1: Per-file coverage check script

**Files:**
- Create: `.github/scripts/check_coverage.py`
- Create: `.github/scripts/tests/test_check_coverage.py`
- Modify: `.github/scripts/Makefile` (`type-check`: `mypy prepare_release check_coverage.py`)

**Interfaces:**
- Produces:
  - CLI: `python check_coverage.py --report <coverage.json> --allowlist <allowlist.toml> [--allow-entries-at-target]` → exit 0/1.
  - CLI: `python check_coverage.py --report <coverage.json> --write-allowlist <allowlist.toml>` → writes floors for every file below 90%, exit 0.
  - `TARGET_PERCENT: Final = 90`
  - `@dataclass(frozen=True) class FileCoverage: percent: float; num_statements: int; missing_lines: list[int]`
  - `@dataclass(frozen=True) class Violation: path: str; percent: float | None; required: int; reason: str; missing_lines: list[int]`
  - `load_report(path: Path) -> dict[str, FileCoverage]` — keys are `coverage.json` `files` keys verbatim; reads `summary.percent_covered`, `summary.num_statements`, `missing_lines`.
  - `load_allowlist(path: Path) -> dict[str, int]` — reads table `[floors]`.
  - `find_violations(report: dict[str, FileCoverage], floors: dict[str, int], allow_entries_at_target: bool) -> list[Violation]` — sorted by path.
  - `format_failure(violations: list[Violation]) -> str`
  - `render_allowlist(report: dict[str, FileCoverage]) -> str`
  - `main(argv: list[str] | None = None) -> int`
  - Errors in input files raise `CoverageCheckError(Exception)`; `main` prints it to stderr and returns 1.

Allowlist format (also what `render_allowlist` writes, keys sorted):

```toml
# Files allowed below 90% line coverage, with the minimum each must keep.
# Lower a floor or add a file only with a reason in the pull request.
# Remove an entry once its file reaches 90%; CI fails until you do.
# Regenerate: python ../.github/scripts/check_coverage.py --report coverage.json --write-allowlist coverage_allowlist.toml

[floors]
"src/lightly_studio/core/foo.py" = 65
```

An empty allowlist is the comment block plus an empty `[floors]` table.

- [ ] **Step 1: Write the failing tests** in `.github/scripts/tests/test_check_coverage.py`. Build reports with a helper `_report(tmp_path, files: dict[str, tuple[float, int, list[int]]]) -> Path` that writes `{"files": {path: {"summary": {"percent_covered": p, "num_statements": n}, "missing_lines": m}}}`. Tests and their assertions:
  - `test_find_violations__file_at_target_passes`: `{"a.py": 90.0}`, no floors → `[]`.
  - `test_find_violations__just_below_target_fails`: `89.995` → one violation, `required == 90`, `reason == "below minimum"`.
  - `test_find_violations__no_statements_passes`: `percent 100.0, num_statements 0` and also `percent 0.0, num_statements 0` → `[]`.
  - `test_find_violations__allowlisted_file_at_floor_passes`: `62.0`, floor `60` → `[]`.
  - `test_find_violations__allowlisted_file_below_floor_fails`: `58.0`, floor `60` → `required == 60`, `reason == "below minimum"`.
  - `test_find_violations__entry_missing_from_report`: floor for `"gone.py"` absent from report → `percent is None`, `reason == "allowlisted but not in the coverage report"`.
  - `test_find_violations__entry_at_target_fails`: `91.0`, floor `60`, flag off → `reason == "reached 90%, remove it from the allowlist"`.
  - `test_find_violations__entry_at_target_allowed_when_flag_set`: same with `allow_entries_at_target=True` → `[]`; and `58.0`, floor `60`, flag on → still one violation.
  - `test_load_allowlist__rejects_invalid_floor`: parametrize floors `"65"`, `65.5`, `-5`, `90`, `true` → `pytest.raises(CoverageCheckError, match="<path key>")`.
  - `test_load_allowlist__missing_floors_table` → `CoverageCheckError`.
  - `test_format_failure__truncates_percent`: a violation at `89.995` prints `"89.99%"`.
  - `test_format_failure__lists_file_coverage_minimum_missing_lines_and_fix`: output contains `"a.py"`, `"58.00%"`, `"60%"`, `"12-14, 20"` (missing lines `[12, 13, 14, 20]` collapsed into ranges), and the lines `"add tests"` and `"coverage_allowlist.toml"`.
  - `test_render_allowlist__rounds_down_to_5`: `{"a.py": 67.9, "b.py": 90.0, "c.py": 4.0, "d.py" (0 statements, 0.0)}` → parsed back with `tomllib`: `{"a.py": 65, "c.py": 0}`.
  - `test_main__passes` / `test_main__fails`: return `0` / `1`; failure text in `capsys` stdout.
  - `test_main__missing_report`: returns `1`, stderr contains `"coverage report not found"`.
  - `test_main__write_allowlist_round_trips`: write, then `main(["--report", r, "--allowlist", out])` returns `0`.

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd .github/scripts && make test`
Expected: FAIL with `ModuleNotFoundError: No module named 'check_coverage'`.

- [ ] **Step 3: Implement `check_coverage.py`** with the interfaces above. `percent_covered` is compared as a raw float against the int minimum. `format_failure` prints one block per file (`path: 58.00% < 60% (missing lines 12-14, 20)`, percent truncated to two decimals with `math.floor(p * 100) / 100`; for a missing entry, no percent), then:
  ```
  To fix, either add tests for these files, or add or lower the file's entry in
  coverage_allowlist.toml and explain why in the pull request.
  ```
  Use the ending `Remove the entry from coverage_allowlist.toml.` instead when every violation is "reached 90%". Floors render as `int(percent // 5 * 5)`. `--allowlist` and `--write-allowlist` are mutually exclusive and one is required.

- [ ] **Step 4: Run tests and static checks**

Run: `cd .github/scripts && make test && make static-checks`
Expected: all pass, mypy reports no issues in `check_coverage.py`.

- [ ] **Step 5: Commit**

```bash
git add .github/scripts/check_coverage.py .github/scripts/tests/test_check_coverage.py .github/scripts/Makefile
git commit -m "ci: add a per-file coverage check script"
```

---

### Task 2: Run the check in Unit Test CI

**Files:**
- Modify: `lightly_studio/pyproject.toml` (add `[tool.coverage.run]` above `[tool.coverage.report]`)
- Modify: `lightly_studio/Makefile` (new `test-postgres-coverage` after `test-postgres`)
- Modify: `lightly_studio_serve/Makefile:30-37` (`test-coverage`)
- Create: `lightly_studio/coverage_allowlist.toml`, `lightly_studio_serve/coverage_allowlist.toml`
- Modify: `.github/workflows/unit_test.yml` (`detect` filters, `test-backend`, `check-lightly-studio-serve`)

**Interfaces:**
- Consumes: Task 1 CLI.
- Produces: `make test-postgres-coverage` (lightly_studio), `make test-coverage` (lightly_studio_serve), both honoring make variable `COVERAGE_CHECK_ARGS` (default empty).

- [ ] **Step 1: Add coverage omit** in `lightly_studio/pyproject.toml`:
  ```toml
  [tool.coverage.run]
  # Generated or not shipped as library code. `examples/` has no `__init__.py`, so it is never
  # measured; listing it makes that explicit.
  omit = ["*/migrations/*", "*/vendor/*", "*/scripts/*", "*/examples/*"]
  ```

- [ ] **Step 2: Add the Make targets.** Shared variable in each Makefile:
  `CHECK_COVERAGE := uv run --no-project python ../.github/scripts/check_coverage.py`
  - `lightly_studio`: `test-postgres-coverage: mock-webapp-dist` runs `uv run pytest --postgres -n 3 --cov=src/lightly_studio --cov-report=json:coverage.json --cov-report=term-missing:skip-covered`, then `$(CHECK_COVERAGE) --report coverage.json --allowlist coverage_allowlist.toml $(COVERAGE_CHECK_ARGS)`. Comment: per-file coverage check run in CI on Postgres; `make test-postgres` stays fast for local use.
  - `lightly_studio_serve`: append the same check line to `test-coverage` and replace its Fast Track comment with the same purpose comment.
  - Create `lightly_studio_serve/coverage_allowlist.toml` as the empty allowlist from Task 1.

- [ ] **Step 3: Generate the `lightly_studio` allowlist on Python 3.11 Postgres**

Run: `cd lightly_studio && TESTCONTAINERS_RYUK_DISABLED=true make test-postgres-coverage` (fails: no allowlist), then
`uv run --no-project python ../.github/scripts/check_coverage.py --report coverage.json --write-allowlist coverage_allowlist.toml`
Expected: about 39 entries, keys start with `src/lightly_studio/`, none under `migrations/`, `vendor/`, `scripts/`, `examples/`.

- [ ] **Step 4: Wire CI** in `.github/workflows/unit_test.yml`:
  - `detect` → `backend` filter: add `.github/scripts/check_coverage.py` and `lightly_studio/coverage_allowlist.toml`. `lightly_studio_serve` filter: add `.github/scripts/check_coverage.py`.
  - `test-backend` → "Run Tests for LightlyStudio": `make ${{ matrix.database == 'Postgres' && 'test-postgres-coverage' || 'test' }}`, plus env `COVERAGE_CHECK_ARGS: ${{ matrix.python != '3.11' && '--allow-entries-at-target' || '' }}` with a comment: one allowlist serves both versions, so only 3.11 asks for entries at 90% to be removed.
  - `check-lightly-studio-serve` → "Tests": `make test-coverage` with the same `COVERAGE_CHECK_ARGS` env and comment.

- [ ] **Step 5: Verify the checks pass and fail correctly**

Run: `cd lightly_studio && TESTCONTAINERS_RYUK_DISABLED=true make test-postgres-coverage` → exit 0.
Run: `cd lightly_studio_serve && make test-coverage` → exit 0.
Then temporarily delete one entry from `lightly_studio/coverage_allowlist.toml` and rerun only the check line (`uv run --no-project python ../.github/scripts/check_coverage.py --report coverage.json --allowlist coverage_allowlist.toml`) → exit 1 naming that file with its missing lines. Restore the entry.

- [ ] **Step 6: Static checks**

Run: `cd lightly_studio && make static-checks`
Expected: pass.

- [ ] **Step 7: Commit**

```bash
git add lightly_studio/pyproject.toml lightly_studio/Makefile lightly_studio/coverage_allowlist.toml \
  lightly_studio_serve/Makefile lightly_studio_serve/coverage_allowlist.toml .github/workflows/unit_test.yml
git commit -m "ci: fail Unit Test CI on backend files below 90% coverage"
```

This commit completes PR 2b. After the PR opens, confirm in the "Backend (3.11, Postgres)" log that the check ran and passed. The 3.15 Postgres entry first runs in the merge queue; if a file measures below its floor there, lower the floor (spec Risks).

---

### Task 3: Remove the backend guardrails from Fast Track

**Files:**
- Delete: `fast_track/src/guardrails/backend/` (`complexity.ts`, `coverage.ts`, `shared.ts` and their tests)
- Modify: `fast_track/src/guardrails/registry.ts` (drop the two backend imports and entries)
- Modify: `fast_track/src/guardrails/shared/full-suite-coverage.ts:28-31` (doc comment names only `frontend/coverage.ts`)
- Modify: `fast_track/README.md` (section "Backend and frontend coverage guardrails" → frontend only; drop the backend row, backend scope sentence and backend local recipe)
- Modify: `.github/workflows/fast_track_guardrails.yml`
- Modify: `Makefile` (root, `fasttrack-check`)
- Modify: `lightly_studio/Makefile` (delete `test-coverage`), `lightly_studio/.gitignore:25` (comment names `make test-postgres-coverage`)

**Interfaces:**
- Consumes: Task 2 (this task is PR 3, stacked on PR 2b's branch).
- Produces: nothing new.

- [ ] **Step 1: Remove the TypeScript guardrails** — delete the directory and registry entries; fix the `full-suite-coverage.ts` comment. `registry.test.ts` needs no change.

- [ ] **Step 2: Run Fast Track checks**

Run: `cd fast_track && make static-checks && make test && make list-guardrails`
Expected: pass; the list shows `frontend/complexity`, `diff-size`, `frontend/coverage` only.

- [ ] **Step 3: Trim the guardrails workflow.** In `fast_track_guardrails.yml` remove the `python`, `backend`, `backend_src`, `backend_serve_src` filters; the "Run backend tests with coverage" and "Run lightly-studio-serve tests with coverage" steps; and the four `BACKEND_*` env vars. Keep Python, uv, "Install backend dependencies" and "Export schema" but gate them on `steps.changes.outputs.frontend == 'true'` only, and rewrite their comments: the frontend guardrails need the backend only to export the schema.

- [ ] **Step 4: Trim root `fasttrack-check`.** Remove `backend_tests_passed`, `backend_serve_tests_passed`, both backend `test-coverage` calls and the `BACKEND_*` vars. Replace `build-lightly_studio_view` (the full build was there for the backend suite's `dist`) with the steps the `test-frontend` CI job uses:
  1. `$(MAKE) -C lightly_studio export-schema export-version`
  2. `$(MAKE) -C lightly_studio_view install`
  3. `$(MAKE) -C lightly_studio_view prebuild` (generates the language and API client sources). Add this target to `lightly_studio_view/Makefile` with the same nvm wrapper as `test-coverage`, so it works when Node is installed only through nvm.

  If any of these fails, set `frontend_tests_passed=false` and skip `lightly_studio_view` `test-coverage`, the way a failed build skipped the backend suite before. Keep `BASE_REF` and the exit logic for the frontend suite and guardrails. Update the target's comment to say frontend coverage.

- [ ] **Step 5: Remove `lightly_studio` `test-coverage`** and update the `.gitignore` comment.

- [ ] **Step 5a: Verify the local check**

Run: `make fasttrack-check`
Expected: the frontend sources are generated, the frontend suite runs, and the guardrails list only `frontend/complexity`, `diff-size`, `frontend/coverage`. No `lightly_studio` build or backend test runs.

- [ ] **Step 6: Verify no references remain**

Run: `git grep -n -e 'BACKEND_COVERAGE_JSON' -e 'BACKEND_SERVE' -e 'backend/coverage' -e 'backend/complexity' -e 'backend_tests_passed' -- ':!.experimental'`
Expected: no output.
Run: `git grep -n 'test-coverage' -- lightly_studio ':!lightly_studio_view'`
Expected: no output (`lightly_studio_serve` and `lightly_studio_view` keep theirs).

- [ ] **Step 7: Commit**

```bash
git add -A fast_track .github/workflows/fast_track_guardrails.yml Makefile lightly_studio/Makefile lightly_studio/.gitignore
git commit -m "ci: remove the backend guardrails from Fast Track"
```

