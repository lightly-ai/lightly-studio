# Record annotation and caption edits (STU-203, issue 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every annotation and caption write saves one `change_action` with a `change_record` per changed entity (full before and after), in the same commit as the edit where the existing code allows it.

**Architecture:** Two new tables. A context manager `track_annotations` / `track_captions` wraps the body of each write resolver: it snapshots the entities before, runs the body (which flushes, not commits), snapshots after, writes the action and records, and commits once. The actor comes from a `ContextVar` that an async router-level dependency sets from `IdentityDep`, so no write function gets new parameters.

**Tech Stack:** FastAPI, SQLModel, Pydantic v2, Alembic, DuckDB + PostgreSQL, pytest.

**Spec:** `.experimental/superpowers/specs/2026-11-30-sample-change-log-design.md` (sections "Tables", "Snapshots", "Recording", "Who acted", "Retention"). The benchmarked prototype is in `.experimental/stu-203-changelog-proto/change_log.py`.

Paths below are relative to `lightly_studio/`; source paths are under `src/lightly_studio/`.

## Status (2026-12-02)

Tasks 1–8 are implemented on `gabriel-stu-203-sample-change-log-history-of-edits-on-a`, not committed. Changes against this plan, made while building:

- `source`, `entity_type` and `op` are plain string columns, not Postgres enum types, so a new entity type (tag, metadata) needs no `ALTER TYPE` migration.
- `record_changes` has no `summary` parameter yet; issue 2 adds it with the summary actions.
- `track_changes` picks the snapshot loader from the entity type, and `ChangeTracker.add_created` / `add_existing` take `entity_ids`.
- `get_by_owner_sample_id` returns `list[ActionWithRecords]` (dataclass with `action`, `records`).
- The cuboid edit goes through `update_annotation_object`, so it moved from Task 5 to Task 6.
- `set_action_context` is listed in `api.replaceable.NOT_REPLACEABLE` (a test requires every route dependency to be listed).
- Not verified: the Alembic revision and every `--postgres` test. Docker was not running.
- `update_annotation_object` takes `action_type` but lost its `commit` parameter (PLR0913). A caller that keeps the change in its own transaction wraps the call in `track_annotations(commit=False)`; `add_annotation_to_object_track` does this.
- `update_parent_track` commits after each descendant migration itself: the nested call joins the outer tracker and no longer commits, and DuckDB needs the child committed before the old track is deleted.
- `update_label_by_object_track_id` flushes its last step; the tracker commits the label update and the record together.
- `bulk_create_classifications` is not wrapped: each page goes through `create_many` and records one `annotation.create` action per page.
- `delete_sequence_track` and `start_sequence_track` need no change: they already record one action through `delete_annotations_by_ids` and `add_annotation_to_object_track`.
- New test helper `tests.helpers_resolvers.get_change_history(session, owner_sample_id, action_type)`. The fixtures now record `annotation.create` / `caption.create`, so tests filter by action type.
- Read endpoint added early (issue 3 scope): `GET /api/samples/{sample_id}/change-log` → `list[ChangeActionView]` via `services/change_log_service`, with `before_label_name` / `after_label_name` resolved in one query. `frame_index` is still always `None`.
- The CHANGELOG BREAKING line follows this plan, but `create_all` adds missing tables to an existing DuckDB file, so a re-index may not be needed. Check before release.

## Global Constraints

- Table names `change_action` and `change_record`; columns exactly as in the spec "Tables" section.
- `change_record.action_id` and `entity_id` are indexed with **no FK**. `actor_user_id` has no FK.
- Index `(owner_sample_id, created_at)` on `change_record`.
- A record whose `before == after` is not written. An action with zero records and no `summary` is not written.
- `source` values: `ui`, `api`, `sdk`, `operator`, `system`. Requests under `/api/v1/` are `api`, the rest `ui`. Nothing set means `system`.
- Snapshot ID loads are batched with `utils.batching.batched` (Postgres 65,535 bind-parameter cap).
- Recording runs for every user (no feature flag in this issue).
- One Alembic revision for both tables, `down_revision = "2bf3ded763b0"`. CHANGELOG entry marked BREAKING for DuckDB (re-index), per the changelog skill.
- Load `python-guide`, `backend-guide` and `clean-code` before editing. Keyword arguments in calls.

## Review Focus

1. **Label change on DuckDB** goes through `annotation_helper.update_annotation_object`: delete (several commits) then reinsert with the same `sample_id`. Expect one `update` record, not a delete plus a create. Test in Task 6.
2. **Nested trackers.** `update_annotation_object` calls `delete_annotation`, which is tracked itself; `update_parent_track` calls `update_annotation_object` per annotation with `commit=False`. Expect exactly one action per outer call. Tests in Tasks 4 and 7.
3. **A failing body** (e.g. `update_bounding_box` on a polygon raises `ValueError`) must leave no action and no record. Test in Task 4 and Task 5.
4. **No-op edit** (same box coordinates sent twice) must leave no action. Test in Task 4.
5. **Large delete** (more IDs than one batch) must not crash on Postgres. Test in Task 4 with `batch_size` patched to 2.

---

## File structure

| File | Responsibility |
|---|---|
| Create `models/change_log.py` | `ChangeActionTable`, `ChangeRecordTable`, enums `ChangeSource`, `ChangeOp`, `ChangeEntityType` |
| Create `models/change_log_snapshot.py` | `AnnotationSnapshot`, `CaptionSnapshot` and their `from_table` builders |
| Create `change_log/action_context.py` | `ActionContext`, `current_action_context()`, `use_action_context()` |
| Create `api/dependencies/action_context.py` | async router dependency that sets the context per request |
| Create `resolvers/change_log_resolver/` | `__init__.py`, `track_annotations.py`, `track_captions.py`, `record_changes.py`, `load_annotation_snapshots.py`, `load_caption_snapshots.py`, `get_by_owner_sample_id.py` (test helper read, reused by issue 3) |
| Create `migrations/versions/<ts>_<rev>_add_change_log.py` | the two tables and the index |
| Modify `api/db_tables.py` | import the two tables |
| Modify `resolvers/dataset_resolver/delete_dataset.py`, `table_coverage_utils.py` | delete history with the dataset; count 40 → 42 handled |
| Modify `api/app.py` | add the dependency to `_create_api_router()` and the v1 router |
| Modify annotation write resolvers (Tasks 5–7) and `resolvers/caption_resolver.py` (Task 8) | wrap the body in a tracker; `commit()` → `flush()` inside it |

PR stack (≤300 lines each incl. tests): **PR 1** Tasks 1–4 · **PR 2** Tasks 5–6 · **PR 3** Tasks 7–8.

---

### Task 1: Tables, migration, dataset delete

**Files:**
- Create: `src/lightly_studio/models/change_log.py`, `src/lightly_studio/migrations/versions/<ts>_<rev>_add_change_log.py`
- Modify: `src/lightly_studio/api/db_tables.py`, `src/lightly_studio/resolvers/dataset_resolver/delete_dataset.py`, `src/lightly_studio/resolvers/dataset_resolver/table_coverage_utils.py`
- Test: `tests/models/test_change_log.py`, `tests/resolvers/dataset_resolver/test_delete_dataset.py` (extend)

**Interfaces:**
- Produces:
  - `class ChangeSource(str, Enum)`: `UI="ui"`, `API="api"`, `SDK="sdk"`, `OPERATOR="operator"`, `SYSTEM="system"`
  - `class ChangeOp(str, Enum)`: `CREATE`, `UPDATE`, `DELETE` (lowercase values)
  - `class ChangeEntityType(str, Enum)`: `ANNOTATION="annotation"`, `CAPTION="caption"`
  - `ChangeActionTable` (`__tablename__="change_action"`): `action_id: UUID` PK default uuid4, `created_at: datetime` UTC default, `dataset_id: UUID | None`, `collection_id: UUID | None`, `actor_user_id: UUID | None`, `actor_email: str | None`, `actor_role: str | None`, `source: ChangeSource`, `action_type: str`, `group_id: UUID | None`, `summary: dict[str, Any] | None` (JSON), `reverts_action_id: UUID | None`
  - `ChangeRecordTable` (`"change_record"`): `record_id` PK, `action_id: UUID` index, `created_at: datetime`, `owner_sample_id: UUID`, `entity_type: ChangeEntityType`, `entity_id: UUID` index, `op: ChangeOp`, `frame_index: int | None`, `before`/`after: dict[str, Any] | None` (JSON); `__table_args__ = (Index("ix_change_record_owner_sample_id_created_at", "owner_sample_id", "created_at"),)`

- [ ] **Step 1: Write the failing test** `test_change_record_roundtrip` in `tests/models/test_change_log.py`: add one `ChangeActionTable(source=ChangeSource.UI, action_type="annotation.update_geometry")` and one `ChangeRecordTable` with `before={"x": 1}`, `after={"x": 2}`, commit, read back; assert `record.before == {"x": 1}` and `action.source == ChangeSource.UI`.
- [ ] **Step 2:** Run `uv run pytest tests/models/test_change_log.py -v`. Expected: FAIL, import error.
- [ ] **Step 3:** Implement the models; import both in `api/db_tables.py`.
- [ ] **Step 4:** Run the test again. Expected: PASS.
- [ ] **Step 5:** Write the Alembic revision by hand (pattern: `1795900000_2bf3ded763b0_add_user_account.py`), `down_revision="2bf3ded763b0"`, JSON columns as `sa.JSON()`, enum columns as `sa.String()` (match what SQLModel emits; check with `uv run pytest --postgres tests/migrations -k head` or the repo's migration check in `MIGRATIONS.md`).
- [ ] **Step 6:** Extend `delete_dataset`: before step 7, delete `change_record` where `action_id IN (select action_id from change_action where dataset_id = :id)`, then `change_action` where `dataset_id = :id`. Bump `_HANDLED_TABLES_COUNT` to 42 with a comment line "change_action and change_record are deleted with their dataset; deep_copy does not copy history".
- [ ] **Step 7:** Test `test_delete_dataset__deletes_change_log` (Postgres-only, like its neighbours): one action with `dataset_id` and one record, delete the dataset, assert both tables are empty. Run `uv run pytest --postgres tests/resolvers/dataset_resolver/test_delete_dataset.py -v`. Expected: PASS.
- [ ] **Step 8: Commit** `feat: add the change log tables`

### Task 2: Snapshots

**Files:**
- Create: `src/lightly_studio/models/change_log_snapshot.py`
- Test: `tests/models/test_change_log_snapshot.py`

**Interfaces:**
- Consumes: `AnnotationCreate`, `CaptionCreate`, `AnnotationBaseTable`, `CaptionTable`
- Produces:
  - `class AnnotationSnapshot(AnnotationCreate)`: `schema_version: Literal[1] = 1`, `sample_id: UUID`, `collection_id: UUID`, `tag_ids: list[UUID] = []`; `@classmethod from_table(cls, annotation: AnnotationBaseTable, collection_id: UUID, tag_ids: Sequence[UUID]) -> AnnotationSnapshot`; `to_json(self) -> dict[str, Any]` = `model_dump(mode="json", exclude_none=True)`
  - `class CaptionSnapshot(CaptionCreate)`: `schema_version`, `sample_id`, `collection_id`; `from_table(cls, caption: CaptionTable, collection_id: UUID)`; `to_json`

`from_table` fills geometry from whichever details row exists (`object_detection_details`, `segmentation_details`, `polygon_details`, `cuboid_3d_details` → `cuboid_3d`, `temporal_span_details` → `start_time_s`/`end_time_s`). `AnnotationCreate` is an `ABC`; if Pydantic refuses to instantiate the subclass, drop `ABC` from the subclass via `class AnnotationSnapshot(AnnotationCreate)` plus a concrete marker, and note it in the PR.

- [ ] **Step 1: Write failing tests**, one per annotation type, using `create_annotation` from `tests.helpers_resolvers`:
  - `test_annotation_snapshot_from_table__object_detection`: box `x=50,y=50,width=20,height=20` → `to_json()` has those four keys, `annotation_type == "object_detection"`, no `polygons` key.
  - `test_annotation_snapshot_from_table__polygon`: `polygons` equals the input polygons.
  - `test_annotation_snapshot_from_table__cuboid_3d`: `to_json()["cuboid_3d"]["px"]` equals the input.
  - `test_annotation_snapshot_from_table__temporal_span`: `start_time_s`/`end_time_s` present.
  - `test_caption_snapshot_from_table`: `text == "test caption"`, `parent_sample_id` matches.
- [ ] **Step 2:** Run `uv run pytest tests/models/test_change_log_snapshot.py -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run again. Expected: PASS.
- [ ] **Step 5: Commit** `feat: add change log snapshots`

### Task 3: Action context and the API dependency

**Files:**
- Create: `src/lightly_studio/change_log/__init__.py` (empty), `src/lightly_studio/change_log/action_context.py`, `src/lightly_studio/api/dependencies/action_context.py`
- Modify: `src/lightly_studio/api/app.py` (`_create_api_router()` and where the v1 router is mounted)
- Test: `tests/change_log/test_action_context.py`, `tests/api/dependencies/test_action_context.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class ActionContext`: `source: ChangeSource`, `actor_user_id: UUID | None = None`, `actor_email: str | None = None`, `actor_role: str | None = None`, `group_id: UUID | None = None`
  - `current_action_context() -> ActionContext` (default `ActionContext(source=ChangeSource.SYSTEM)`)
  - `use_action_context(context: ActionContext) -> ContextManager[None]` (sets and resets the `ContextVar`)
  - `async def set_action_context(request: Request, identity: IdentityDep) -> None` in `api/dependencies/action_context.py`: source `api` if `request.url.path` starts with `/api/v1/`, else `ui`; `X-Action-Source: sdk` overrides to `sdk`; `X-Action-Group` parsed as UUID, invalid → `None`. It does not reset the var: each request runs in its own task context.

Must be `async`: a value set in a sync dependency is lost before the endpoint runs (prototype `test_contextvar.py`).

- [ ] **Step 1: Write failing tests:**
  - `test_current_action_context__default_is_system`
  - `test_use_action_context__resets_after_block`
  - `test_set_action_context__ui_request`: mount a tiny route on a test `APIRouter` with the dependency, whose sync endpoint returns `current_action_context()`; call `/api/collections/x` → `source == "ui"`, `actor_role == "admin"`, `actor_email is None`.
  - `test_set_action_context__v1_request` → `source == "api"`.
  - `test_set_action_context__sdk_header` → `source == "sdk"`.
  - `test_set_action_context__group_header` valid UUID → `group_id` set; `"not-a-uuid"` → `None`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement; add `dependencies=[Depends(action_context.set_action_context)]` to the `/api` router and the v1 router.
- [ ] **Step 4:** Run the new tests plus `uv run pytest tests/api -x -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: note who sends each API request for the change log`

### Task 4: The trackers

**Files:**
- Create: `src/lightly_studio/resolvers/change_log_resolver/{__init__,record_changes,load_annotation_snapshots,load_caption_snapshots,track_annotations,track_captions,get_by_owner_sample_id}.py`
- Test: `tests/resolvers/change_log_resolver/test_track_annotations.py`, `test_track_captions.py`

**Interfaces:**
- Consumes: Task 1 tables, Task 2 snapshots, Task 3 `current_action_context()`
- Produces:
  - `load_annotation_snapshots(session, annotation_ids: Sequence[UUID]) -> dict[UUID, AnnotationSnapshot]`: batched, `selectinload` of all details, `populate_existing=True`, one query for `collection_id` and one for tag ids.
  - `load_caption_snapshots(session, caption_ids) -> dict[UUID, CaptionSnapshot]`
  - `record_changes(session, action_type: str, entity_type: ChangeEntityType, before: Mapping[UUID, Snapshot], after: Mapping[UUID, Snapshot], summary: dict[str, Any] | None = None) -> UUID | None`: adds one action and its records (bulk `insert`), skips equal pairs, returns `None` and adds nothing when no record and no summary. `owner_sample_id = snapshot.parent_sample_id`, `frame_index = None` (issue 3 fills it). `dataset_id`/`collection_id` from the first snapshot's collection.
  - `track_annotations(session, action_type: str, annotation_ids: Sequence[UUID] = (), commit: bool = True) -> ContextManager[AnnotationTracker]`
  - `class AnnotationTracker`: `add_created(annotation_ids: Sequence[UUID]) -> None`, `add_existing(annotation_ids: Sequence[UUID]) -> None` (snapshots ids found mid-body, e.g. a whole track)
  - `track_captions(...)` / `CaptionTracker`: same shape.
  - `get_by_owner_sample_id(session, owner_sample_id: UUID) -> list[tuple[ChangeActionTable, list[ChangeRecordTable]]]`, newest first.

Tracker algorithm (spec "Recording"): load before → yield → on exception `session.rollback()` and re-raise → load after for before-ids + created ids → `record_changes` → `session.commit()` if `commit` else `session.flush()`.

Nesting: a module `ContextVar[AnnotationTracker | None]`. If one is active, the inner call adds its ids to the outer tracker (`add_existing` skips ids already snapshotted), yields the outer tracker, and neither records nor commits. Only the outermost records.

- [ ] **Step 1: Write failing tests** (each states its box values in the body):
  - `test_track_annotations__records_update`: box 50,50,20,20 → body sets `x=60` and flushes → one action `action_type="test.edit"`, one record `op="update"`, `before["x"]==50`, `after["x"]==60`, `owner_sample_id == image.sample_id`.
  - `test_track_annotations__records_create` via `add_created` → `op="create"`, `before is None`.
  - `test_track_annotations__records_delete` → `op="delete"`, `after is None`.
  - `test_track_annotations__no_change_writes_nothing` → zero actions.
  - `test_track_annotations__body_raises_writes_nothing`: body sets `x=60`, raises `ValueError` → zero actions and box still `x==50`.
  - `test_track_annotations__nested_writes_one_action`: outer on id A, inner on id B, both edited → one action, two records.
  - `test_track_annotations__commit_false_leaves_transaction_open`: after the block `session.rollback()` → zero actions.
  - `test_track_annotations__uses_action_context`: inside `use_action_context(ActionContext(source=ChangeSource.UI, actor_email="ana@example.com", actor_role="labeler"))` → action has those values.
  - `test_load_annotation_snapshots__batches`: patch `batching.DEFAULT_BATCH_SIZE` (or the call's `batch_size`) to 2, three annotations → three snapshots.
  - `test_track_captions__records_update`: text "a" → "b".
- [ ] **Step 2:** Run `uv run pytest tests/resolvers/change_log_resolver -v`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run again on DuckDB and with `--postgres`. Expected: PASS.
- [ ] **Step 5:** Run `make static-checks`. Expected: clean.
- [ ] **Step 6: Commit** `feat: add the change log trackers`. **PR 1 ends here.**

### Task 5: Geometry edits

**Files:**
- Modify: `resolvers/annotation_resolver/update_bounding_box.py`, `update_polygons.py`, `update_segmentation_mask.py`, `update_temporal_span.py` (cuboid moved to Task 6)
- Test: one new test per resolver in the existing test files under `tests/resolvers/annotations/`

**Interfaces:**
- Consumes: `change_log_resolver.track_annotations`
- Produces: `action_type` names `annotation.update_geometry` (box, polygons, mask, cuboid) and `annotation.update_temporal_span`.

Pattern for each: wrap the body from the lookup to the end in `with change_log_resolver.track_annotations(session=session, action_type=..., annotation_ids=[annotation_id]):`, replace the inner `session.commit()` with `session.flush()`, drop the resolver's own `try/except rollback` (the tracker does it), `session.refresh(annotation)` after the block. `update_cuboid_3d` goes through `update_annotation_object`; pass the tracker around the helper call (Task 6 makes the helper safe to nest).

- [ ] **Step 1: Write failing tests**, e.g. `test_update_bounding_box__records_change`: box 50,50,20,20 → update to 11,22,111,222 → `change_log_resolver.get_by_owner_sample_id(...)` has one action `annotation.update_geometry` with `before["x"]==50`, `after["x"]==11`. Same shape for polygons, mask, temporal span, cuboid. Plus `test_update_bounding_box__polygon_records_nothing`: the `ValueError` path leaves zero actions.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the five test files plus `tests/services/annotations_service`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: record annotation geometry edits`

### Task 6: Create, delete and label change

**Files:**
- Modify: `resolvers/annotation_resolver/create_many.py`, `delete_annotations_by_ids.py`, `annotation_helper.py`, `update_annotation_label.py`, `update_cuboid_3d.py`, `bulk_create_classifications.py`
- Test: `tests/resolvers/annotations/test_annotations_base_delete_annotations.py`, `test_annotations_update_annotation_label.py`, `test_create_many_*.py`

**Interfaces:**
- Produces: `annotation.create`, `annotation.delete`, `annotation.update_label`.

Notes:
- `create_many`: tracker with no ids; `tracker.add_created(ids)` before returning. Imports also go through here and get full records until issue 2 adds the summary action; that is expected on this stack.
- `delete_annotations_by_ids`: tracker around the whole body with the existing ids. The body keeps its commits (DuckDB FK); the record goes in the last commit. Update the docstring: "The change log record is saved in the last commit."
- `update_annotation_object`: tracker with `[annotation.sample_id]` and `commit=commit`, action type passed in as a new parameter `action_type: str` from each caller (`annotation.update_label`, `annotation.update_geometry`, `annotation.update_track`). The inner `delete_annotation` joins it, so the result is one `update` record.

- [ ] **Step 1: Write failing tests:**
  - `test_create_many__records_create`: two boxes → one action, two `create` records.
  - `test_delete_annotations_by_ids__records_delete`: one action, `op="delete"`, `before["x"]==50`.
  - `test_update_annotation_label__records_one_update`: label "car" → "truck" → exactly one action, one record `op="update"`, `before["annotation_label_id"] == car_id`, `after[...] == truck_id`.
  - `test_bulk_create_classifications__records_create`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `uv run pytest tests/resolvers/annotations tests/services/annotations_service tests/api/routes/api -q`, DuckDB and `--postgres`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: record annotation creates, deletes and label changes`. **PR 2 ends here.**

### Task 7: Track edits

**Files:**
- Modify: `resolvers/annotation_resolver/update_label_by_object_track_id.py`, `resolvers/object_track_resolver/add_annotation_to_object_track.py`, `update_parent_track.py`, `services/object_track_service/interpolate_cuboids.py`, `services/recording_service/extend_sequence_track.py`, `delete_sequence_track.py`
- Test: matching files under `tests/resolvers/object_track_resolver/` and `tests/services/`

**Interfaces:**
- Produces: `annotation.update_track`, `annotation.update_label` (track-wide), `annotation.interpolate`.

Each gesture is one outer tracker; the per-annotation helper calls inside it join. Where the ids are only known mid-body (all annotations of a track), call `tracker.add_existing(ids)` before changing them. `start_sequence_track` holds `FOR UPDATE` and runs in the caller's transaction: use `commit=False` there.

- [ ] **Step 1: Write failing tests:** `test_update_label_by_object_track_id__one_action_per_track` (track with 3 annotations → one action, 3 records); `test_update_parent_track__one_action`; `test_interpolate_cuboids__one_action`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the touched test folders on DuckDB and `--postgres`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: record track edits in the change log`

### Task 8: Caption edits

**Files:**
- Modify: `resolvers/caption_resolver.py` (`create_many`, `update`, `delete_caption`)
- Test: `tests/resolvers/test_caption_resolver.py`

**Interfaces:**
- Produces: `caption.create`, `caption.update`, `caption.delete`.

- [ ] **Step 1: Write failing tests:** `test_update__records_change` (text "a" → "b"), `test_update__temporal_span_records_change`, `test_delete_caption__records_delete`, `test_create_many__records_create`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement (same pattern as Task 5; `delete_caption` and `update` become one commit).
- [ ] **Step 4:** Run `uv run pytest tests/resolvers/test_caption_resolver.py tests/api -q` and `make static-checks`. Expected: PASS.
- [ ] **Step 5:** Add the BREAKING CHANGELOG entry (changelog skill).
- [ ] **Step 6: Commit** `feat: record caption edits in the change log`. **PR 3 ends here.**

---

## Out of this plan (next plans)

- Issue 2: operator/SDK actor, summary actions for imports and cascade deletes (the outer summary tracker swallows nested records).
- Issue 3: history endpoint, `frame_index` and video/MCAP owner mapping, feature flag, panel.
- Issue 6: one-commit delete and label change on Postgres.
