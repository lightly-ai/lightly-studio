# Track Quality Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Compute per-tick speed, size change and heading change for every cuboid track of an MCAP sequence, flag implausible values, and show them in a movable, hideable "Track quality" panel with timeline markers.

**Architecture:** Pure Python functions compute values and warnings; a recording service loads the sequence's stored cuboids, maps them to the world frame with `WorldPoses`, and a new route `GET /datasets/{dataset_id}/mcap-sequences/{sequence_id}/track-quality` returns the result. The frontend fetches it only while the panel is shown, renders the selected cuboid's track in a generic, reusable `TimeSeriesPlot` (grouped ECharts charts, no track knowledge), and draws ▲ markers on the timeline track rows.

**Tech Stack:** FastAPI, SQLModel, pytest; SvelteKit 5 (runes), TanStack Svelte Query, paneforge, ECharts, Vitest + Testing Library.

**Spec:** `.experimental/superpowers/specs/2026-11-27-track-quality-panel-design.md`

## Global Constraints

- Before editing, load the skills from `AGENTS.md`: python-guide, backend-guide, clean-code for `lightly_studio/**`; frontend-guide, clean-code for `lightly_studio_view/**`; changelog for `CHANGELOG.md`; glossary for UI text.
- Work on a feature branch, not `main` (e.g. `feature/track-quality-panel`).
- Commit messages: no `Co-Authored-By` trailer.
- UI text uses "annotation", "annotation class", "annotation source"; never "label" as a noun.
- `lightly_studio/openapi.json` and `lightly_studio_view/src/lib/api/lightly_studio_local/` are gitignored: regenerate locally (`cd lightly_studio && uv run src/lightly_studio/export_schema.py`, then `cd lightly_studio_view && npm run generate-api-client`), never commit them.
- Only stored cuboids (`interpolated == False`) give values; interpolated cuboids count as present for gaps only.
- Annotation sources are never mixed within one series.
- Thresholds (one constants block in the warnings module): median factor `3.0`; minimum values with a median `3`; speed floor `2.0` m/s above median; size floor `10.0` %; heading spike floor `20.0`°; heading flip `150.0`°; gap more than `5` ticks.
- No request for track quality while the panel is hidden; the track list request stays unchanged.
- Storage keys follow `lightlyStudio_pointCloud*` and use session storage like the camera strip.
- Validation: backend `cd lightly_studio && make static-checks && uv run pytest <tests>`; frontend `cd lightly_studio_view && make static-checks && npm run test:unit -- --run <paths>`.

## Review Focus

1. Yaw wrap: headings 179° then -179° are a 2° change, not 358° (Task 1 test).
2. Two stored cuboids with equal or missing timestamps: speed is `None`, no `ZeroDivisionError` (Task 1 test).
3. A cuboid dimension of 0: that dimension is skipped for size change, no `ZeroDivisionError` (Task 1 test).
4. A track with one stored cuboid, or only interpolated cuboids: empty `values`, only the gap rule can fire, the panel says there are no stored cuboids (Tasks 3 and 7 tests).
5. A selected cuboid that is not part of a track: the panel shows "The selected cuboid is not part of a track." instead of an empty chart (Task 7 test).

---

## File Structure

Backend (`lightly_studio/src/lightly_studio/`):
- Create `models/track_quality.py`: API views and the warning rule enum.
- Create `services/object_track_service/track_quality_values.py`: `QualityCuboid`, `yaw_degrees`, `compute_values`.
- Create `services/object_track_service/track_quality_warnings.py`: thresholds, `find_warnings`.
- Create `services/recording_service/get_track_quality.py`: loads data, maps frames, assembles views.
- Modify `services/recording_service/__init__.py`: export `get_track_quality`.
- Create `api/routes/mcap_sequences/get_track_quality.py`; modify `api/routes/mcap_sequences/__init__.py`.

Frontend (`lightly_studio_view/src/lib/components/PointCloudLabelingWorkspace/`):
- Create `lightly_studio_view/src/lib/components/TimeSeriesPlot/`: generic plot (`types.ts`, `buildTimeSeriesOption.ts`, `TimeSeriesPlot.svelte`, `index.ts`, tests).
- Create `TrackQualityPanel/`: `useTrackQuality.svelte.ts`, `selectTrackQuality.ts`, `trackQualityToTimeSeries.ts`, `TrackQualityPanel.svelte`, `index.ts`, tests.
- Create `FrameTimeline/invalidateSequenceTrackQueries.ts`.
- Modify `useWorkspaceEditing/useWorkspaceEditing.svelte.ts`, `useStartSequenceTrack/`, `useExtendSequenceTrack/`, `useDeleteSequenceTrack/` (invalidation).
- Modify `useWorkspacePresentation/useWorkspacePresentation.svelte.ts`, `createWorkspaceController.svelte.ts`, `pointCloudWorkspaceLayoutContext.svelte.ts`, `WorkspaceChrome/WorkspaceChrome.svelte`, `PointCloudWorkspaceMainColumn.svelte` (panel layout).
- Modify `FrameTimeline/FrameTimeline.svelte`, `FrameTimeline/TrackTimelineRows/TrackTimelineRows.svelte`, `FrameTimeline/TrackTimelineRows/TrackTimelineRow/TrackTimelineRow.svelte` (markers).

---

### Task 1: Per-tick values

**Files:**
- Create: `lightly_studio/src/lightly_studio/models/track_quality.py`
- Create: `lightly_studio/src/lightly_studio/services/object_track_service/track_quality_values.py`
- Test: `lightly_studio/tests/services/object_track_service/test_track_quality_values.py`

**Interfaces:**
- Produces, in `models/track_quality.py` (pydantic `BaseModel`s, like `models/mcap_sequence_tracks.py`):
  - `TrackQualityTickView(seq_number: int, annotation_id: UUID, speed_mps: float | None, size_change_percent: float, heading_change_degrees: float)`
  - `TrackQualityWarningRule(str, Enum)`: `SPEED_SPIKE = "speed_spike"`, `SIZE_CHANGE = "size_change"`, `HEADING_FLIP = "heading_flip"`, `HEADING_SPIKE = "heading_spike"`, `GAP = "gap"`
  - `TrackQualityWarningView(rule: TrackQualityWarningRule, seq_number: int, end_seq_number: int, value: float)`
  - `TrackQualityView(object_track_id: UUID, annotation_source_id: UUID, in_world_frame: bool, values: list[TrackQualityTickView], warnings: list[TrackQualityWarningView])`
  - `TrackQualityListView(tracks: list[TrackQualityView])`
- Produces, in `track_quality_values.py`:
  - `@dataclass(frozen=True) class QualityCuboid: seq_number: int; annotation_id: UUID; timestamp_ns: int | None; center: tuple[float, float, float]; size: tuple[float, float, float]; rotation: tuple[float, float, float, float]` (quaternion x, y, z, w, in the frame the values are computed in)
  - `yaw_degrees(rotation: tuple[float, float, float, float]) -> float` (z up, `atan2(2(wz + xy), 1 - 2(y² + z²))`, in degrees)
  - `compute_values(cuboids: Sequence[QualityCuboid]) -> list[TrackQualityTickView]`: input sorted by `seq_number`, stored cuboids only; one entry per consecutive pair `a → b`, attached to `b`.

- [ ] **Step 1: Write the failing tests**

Use a local helper `_cuboid(seq_number, timestamp_ns, x=0.0, size=(4.0, 2.0, 1.5), yaw=0.0)` that builds a `QualityCuboid` with `center=(x, 0.0, 0.0)` and a z-rotation quaternion of `yaw` degrees.

```python
def test_compute_values__speed() -> None:
    values = compute_values([_cuboid(0, 0, x=0.0), _cuboid(1, 500_000_000, x=5.0)])
    assert [v.seq_number for v in values] == [1]
    assert values[0].speed_mps == pytest.approx(10.0)

def test_compute_values__first_cuboid_has_no_values() -> None:
    assert compute_values([_cuboid(0, 0)]) == []

def test_compute_values__speed_none_for_missing_or_equal_timestamps() -> None:
    values = compute_values([_cuboid(0, None), _cuboid(1, 100, x=1.0), _cuboid(2, 100, x=2.0)])
    assert [v.speed_mps for v in values] == [None, None]

def test_compute_values__size_change_is_largest_relative_dimension_change() -> None:
    values = compute_values([_cuboid(0, 0), _cuboid(1, 100, size=(5.0, 2.1, 1.5))])
    assert values[0].size_change_percent == pytest.approx(25.0)

def test_compute_values__size_change_skips_zero_dimension() -> None:
    values = compute_values([_cuboid(0, 0, size=(4.0, 0.0, 1.5)), _cuboid(1, 100, size=(4.0, 1.0, 1.5))])
    assert values[0].size_change_percent == pytest.approx(0.0)

def test_compute_values__heading_change_wraps() -> None:
    values = compute_values([_cuboid(0, 0, yaw=179.0), _cuboid(1, 100, yaw=-179.0)])
    assert values[0].heading_change_degrees == pytest.approx(2.0)

def test_compute_values__heading_flip() -> None:
    values = compute_values([_cuboid(0, 0, yaw=0.0), _cuboid(1, 100, yaw=180.0)])
    assert values[0].heading_change_degrees == pytest.approx(180.0)

def test_yaw_degrees() -> None:
    assert yaw_degrees((0.0, 0.0, math.sin(math.radians(45)), math.cos(math.radians(45)))) == pytest.approx(90.0)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd lightly_studio && uv run pytest tests/services/object_track_service/test_track_quality_values.py -v`
Expected: FAIL with `ModuleNotFoundError` / `ImportError`.

- [ ] **Step 3: Implement the models and `compute_values`**

Speed is the Euclidean center distance divided by `(b.timestamp_ns - a.timestamp_ns) / 1e9`; `None` when either timestamp is `None` or the difference is `<= 0`. Size change is `max(|b.d - a.d| / a.d) * 100` over dimensions with `a.d > 0`, `0.0` if none. Heading change is `abs(((yaw_b - yaw_a + 180) % 360) - 180)`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd lightly_studio && uv run pytest tests/services/object_track_service/test_track_quality_values.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lightly_studio/src/lightly_studio/models/track_quality.py lightly_studio/src/lightly_studio/services/object_track_service/track_quality_values.py lightly_studio/tests/services/object_track_service/test_track_quality_values.py
git commit -m "feat: compute per-tick values of cuboid tracks"
```

### Task 2: Warning rules

**Files:**
- Create: `lightly_studio/src/lightly_studio/services/object_track_service/track_quality_warnings.py`
- Test: `lightly_studio/tests/services/object_track_service/test_track_quality_warnings.py`

**Interfaces:**
- Consumes: `TrackQualityTickView`, `TrackQualityWarningView`, `TrackQualityWarningRule` (Task 1).
- Produces: `find_warnings(values: Sequence[TrackQualityTickView], covered_seq_numbers: Sequence[int]) -> list[TrackQualityWarningView]`. `covered_seq_numbers` are the ticks with any cuboid of the track (stored or interpolated). Result sorted by `seq_number`, then `rule`.
- Constants (module level, names fixed): `MEDIAN_FACTOR = 3.0`, `MIN_VALUES_FOR_MEDIAN = 3`, `SPEED_FLOOR_MPS = 2.0`, `SIZE_CHANGE_FLOOR_PERCENT = 10.0`, `HEADING_SPIKE_FLOOR_DEGREES = 20.0`, `HEADING_FLIP_DEGREES = 150.0`, `MAX_GAP_TICKS = 5`.

Rules (exactly as in the spec):
- `speed_spike`: `speed > MEDIAN_FACTOR * median and speed - median > SPEED_FLOOR_MPS`; median over non-`None` speeds; needs at least `MIN_VALUES_FOR_MEDIAN` speeds.
- `size_change`: `change > MEDIAN_FACTOR * median and change > SIZE_CHANGE_FLOOR_PERCENT`; needs `MIN_VALUES_FOR_MEDIAN` values.
- `heading_flip`: `change >= HEADING_FLIP_DEGREES`, always.
- `heading_spike`: `change > MEDIAN_FACTOR * median and change > HEADING_SPIKE_FLOOR_DEGREES and change < HEADING_FLIP_DEGREES`; needs `MIN_VALUES_FOR_MEDIAN` values.
- `gap`: for consecutive sorted covered ticks `a, b` with `b - a - 1 > MAX_GAP_TICKS`: `seq_number=a+1`, `end_seq_number=b-1`, `value=b-a-1`.
- For all other rules `end_seq_number == seq_number` and `value` is the flagged value.

- [ ] **Step 1: Write the failing tests**

Use a local helper `_tick(seq, speed=10.0, size=1.0, heading=1.0)`.

```python
def test_find_warnings__speed_spike() -> None:
    values = [_tick(1), _tick(2), _tick(3), _tick(4, speed=40.0)]
    warnings = find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4])
    assert [(w.rule, w.seq_number, w.value) for w in warnings] == [(TrackQualityWarningRule.SPEED_SPIKE, 4, 40.0)]

def test_find_warnings__slow_object_is_not_flagged() -> None:
    values = [_tick(1, speed=0.1), _tick(2, speed=0.1), _tick(3, speed=0.1), _tick(4, speed=1.5)]
    assert find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4]) == []

def test_find_warnings__median_rules_need_three_values() -> None:
    values = [_tick(1, speed=1.0, size=1.0), _tick(2, speed=50.0, size=80.0)]
    assert find_warnings(values, covered_seq_numbers=[0, 1, 2]) == []

def test_find_warnings__size_change() -> None:
    values = [_tick(1), _tick(2), _tick(3), _tick(4, size=38.0)]
    rules = [w.rule for w in find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4])]
    assert rules == [TrackQualityWarningRule.SIZE_CHANGE]

def test_find_warnings__heading_flip_without_median() -> None:
    warnings = find_warnings([_tick(1, heading=178.0)], covered_seq_numbers=[0, 1])
    assert [(w.rule, w.value) for w in warnings] == [(TrackQualityWarningRule.HEADING_FLIP, 178.0)]

def test_find_warnings__heading_spike_below_flip() -> None:
    values = [_tick(1), _tick(2), _tick(3), _tick(4, heading=45.0)]
    rules = [w.rule for w in find_warnings(values, covered_seq_numbers=[0, 1, 2, 3, 4])]
    assert rules == [TrackQualityWarningRule.HEADING_SPIKE]

def test_find_warnings__gap() -> None:
    warnings = find_warnings([], covered_seq_numbers=[0, 1, 8])
    assert [(w.rule, w.seq_number, w.end_seq_number, w.value) for w in warnings] == [
        (TrackQualityWarningRule.GAP, 2, 7, 6.0)
    ]

def test_find_warnings__gap_of_five_is_allowed() -> None:
    assert find_warnings([], covered_seq_numbers=[0, 6]) == []
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd lightly_studio && uv run pytest tests/services/object_track_service/test_track_quality_warnings.py -v`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement `find_warnings` in `track_quality_warnings.py`**

Use `statistics.median`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd lightly_studio && uv run pytest tests/services/object_track_service/test_track_quality_warnings.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lightly_studio/src/lightly_studio/services/object_track_service/track_quality_warnings.py lightly_studio/tests/services/object_track_service/test_track_quality_warnings.py
git commit -m "feat: flag implausible values of cuboid tracks"
```

### Task 3: Track quality service

**Files:**
- Create: `lightly_studio/src/lightly_studio/services/recording_service/get_track_quality.py`
- Modify: `lightly_studio/src/lightly_studio/services/recording_service/__init__.py` (export `get_track_quality`)
- Test: `lightly_studio/tests/services/recording_service/test_get_track_quality.py`

**Interfaces:**
- Consumes: `compute_values`, `QualityCuboid` (Task 1), `find_warnings` (Task 2); `get_ticks(session, dataset_id, sequence_id)` from `services/recording_service/get_ticks.py`; `mcap_sequence_track_resolver.get_all(session, dataset_id, sequence_id, annotation_source_id)`; `annotation_resolver.get_cuboids_by_object_track_ids(session, object_track_ids)`; `world_poses.load_world_poses(session, sequence_id, start_ns, end_ns)`, `WorldPoses.world_frame_of`, `WorldPoses.map_pose`; `TransformNotFoundError` from `core/mcap/errors.py`.
- Produces: `get_track_quality(session: Session, dataset_id: UUID, sequence_id: UUID, annotation_source_id: UUID | None = None) -> TrackQualityListView | None`. `None` when `get_ticks` returns `None`. One `TrackQualityView` per `SequenceTrackView` of `get_all`, same order.

Behavior:
- Timestamps come from the tick list (`seq_number → timestamp_ns`); geometry from `get_cuboids_by_object_track_ids`, matched by annotation `sample_id`.
- Load `WorldPoses` once for the min/max tick timestamps of the sequence.
- Per track: map every stored cuboid's center and rotation to `world.world_frame_of(<frame_id of the first stored cuboid>)`. If `world` is `None`, the world frame is `None`, a stored cuboid has no timestamp, or `map_pose` raises `TransformNotFoundError`, use the stored poses for the whole track and set `in_world_frame=False`.
- `covered_seq_numbers` = all annotations of the track (stored and interpolated).

- [ ] **Step 1: Write the failing tests**

Build data with `tests/services/object_track_service/helpers.py` (`create_scene`, `add_sequence`, `create_track`, `add_cuboid`). Without stored transforms, `in_world_frame` is `False`.

```python
def test_get_track_quality__values_and_warnings(db_session: Session) -> None:
    # Stored cuboids at x = 0, 1, 2, 3, 13 with 1 s between ticks: speed 1, 1, 1, 10.
    ...
    result = recording_service.get_track_quality(session=db_session, dataset_id=scene.dataset_id, sequence_id=sequence_id)
    assert result is not None
    track = result.tracks[0]
    assert track.in_world_frame is False
    assert [v.speed_mps for v in track.values] == pytest.approx([1.0, 1.0, 1.0, 10.0])
    assert [(w.rule, w.seq_number) for w in track.warnings] == [(TrackQualityWarningRule.SPEED_SPIKE, 4)]

def test_get_track_quality__skips_interpolated_cuboids(db_session: Session) -> None:
    # Stored at ticks 0 and 2, interpolated at tick 1.
    ...
    assert [v.seq_number for v in result.tracks[0].values] == [2]

def test_get_track_quality__only_interpolated_cuboids(db_session: Session) -> None:
    ...
    assert result.tracks[0].values == []
    assert result.tracks[0].warnings == []

def test_get_track_quality__separates_annotation_sources(db_session: Session) -> None:
    # Same track, cuboids in sources "gt" and "pred": two TrackQualityViews.
    ...
    assert len(result.tracks) == 2
    assert {t.annotation_source_id for t in result.tracks} == {gt_id, pred_id}

def test_get_track_quality__filters_annotation_source(db_session: Session) -> None:
    ...
    assert [t.annotation_source_id for t in result.tracks] == [gt_id]

def test_get_track_quality__sequence_outside_dataset(db_session: Session) -> None:
    assert recording_service.get_track_quality(session=db_session, dataset_id=uuid4(), sequence_id=sequence_id) is None
```

Add one test with stored transforms (`test_get_track_quality__world_frame`) that asserts `in_world_frame is True` and that a cuboid standing still in the world while the sensor frame moves has speed `≈ 0`. Build the transforms the way `tests/services/recording_service/test_world_poses.py` or `tests/services/object_track_service/test_interpolate_cuboids.py` does.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd lightly_studio && uv run pytest tests/services/recording_service/test_get_track_quality.py -v`
Expected: FAIL with `AttributeError: module ... has no attribute 'get_track_quality'`.

- [ ] **Step 3: Implement `get_track_quality`**

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd lightly_studio && uv run pytest tests/services/recording_service/test_get_track_quality.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lightly_studio/src/lightly_studio/services/recording_service/ lightly_studio/tests/services/recording_service/test_get_track_quality.py
git commit -m "feat: get the track quality of an MCAP sequence"
```

### Task 4: Track quality route

**Files:**
- Create: `lightly_studio/src/lightly_studio/api/routes/mcap_sequences/get_track_quality.py`
- Modify: `lightly_studio/src/lightly_studio/api/routes/mcap_sequences/__init__.py`
- Test: `lightly_studio/tests/api/routes/mcap_sequences/test_get_track_quality.py`

**Interfaces:**
- Consumes: `recording_service.get_track_quality` (Task 3).
- Produces: `GET /datasets/{dataset_id}/mcap-sequences/{sequence_id}/track-quality?annotation_source_id=<uuid>` → `TrackQualityListView`; 404 via `NotFoundError` when the service returns `None`. Router `get_track_quality_router`, handler `get_track_quality` (generated client: `getTrackQualityOptions`). Mirror `get_sequence_tracks.py`, without `target_frame_id`.

- [ ] **Step 1: Write the failing tests**

```python
def test_get_track_quality(test_client: TestClient, db_session: Session) -> None:
    ...
    response = test_client.get(f"/datasets/{scene.dataset_id}/mcap-sequences/{sequence_id}/track-quality")
    assert response.status_code == HTTP_STATUS_OK
    assert len(response.json()["tracks"]) == 1

def test_get_track_quality__not_found(test_client: TestClient, db_session: Session) -> None:
    response = test_client.get(f"/datasets/{uuid4()}/mcap-sequences/{uuid4()}/track-quality")
    assert response.status_code == HTTP_STATUS_NOT_FOUND
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd lightly_studio && uv run pytest tests/api/routes/mcap_sequences/test_get_track_quality.py -v`
Expected: FAIL with 404 on the first test.

- [ ] **Step 3: Add the route and include its router after `get_sequence_tracks_router`**

- [ ] **Step 4: Run the tests and backend static checks**

Run: `cd lightly_studio && uv run pytest tests/api/routes/mcap_sequences/test_get_track_quality.py tests/services/recording_service/test_get_track_quality.py tests/services/object_track_service -v && make static-checks`
Expected: PASS, no static check errors.

- [ ] **Step 5: Regenerate the API client locally (not committed)**

Run: `cd lightly_studio && uv run src/lightly_studio/export_schema.py && cd ../lightly_studio_view && npm run generate-api-client`
Expected: `getTrackQualityOptions` exists in `src/lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts`.

- [ ] **Step 6: Commit**

```bash
git add lightly_studio/src/lightly_studio/api/routes/mcap_sequences/ lightly_studio/tests/api/routes/mcap_sequences/test_get_track_quality.py
git commit -m "feat: add the track quality route of MCAP sequences"
```

### Task 5: Query and shared refresh

**Files:**
- Create: `lightly_studio_view/src/lib/components/PointCloudLabelingWorkspace/TrackQualityPanel/useTrackQuality.svelte.ts`
- Create: `lightly_studio_view/src/lib/components/PointCloudLabelingWorkspace/FrameTimeline/invalidateSequenceTrackQueries.ts`
- Modify: `useWorkspaceEditing/useWorkspaceEditing.svelte.ts` (`refreshTracks`), `useStartSequenceTrack/useStartSequenceTrack.svelte.ts`, `useExtendSequenceTrack/useExtendSequenceTrack.svelte.ts`, `useDeleteSequenceTrack/useDeleteSequenceTrack.svelte.ts`
- Test: `FrameTimeline/invalidateSequenceTrackQueries.test.ts`, `TrackQualityPanel/useTrackQuality.svelte.test.ts`

**Interfaces:**
- Consumes: `getTrackQualityOptions` (generated, Task 4), `getSequenceTracksSequenceQueryKey`.
- Produces:
  - `getTrackQualitySequenceQueryKey({ datasetId, sequenceId }): unknown[]` = `[{ _id: 'getTrackQuality', path: { dataset_id, sequence_id } }]` (in `invalidateSequenceTrackQueries.ts`).
  - `invalidateSequenceTrackQueries(queryClient: QueryClient, sequence: { datasetId: string; sequenceId: string }): Promise<void>`: invalidates the sequence tracks key and the track quality key.
  - `useTrackQuality(getParams: () => { datasetId: string; sequenceId: string; enabled: boolean }): { query }`, `enabled` is `params.enabled && Boolean(datasetId) && Boolean(sequenceId)`.
- Replace each existing tracks-only invalidation in the four modified files with `invalidateSequenceTrackQueries`.

- [ ] **Step 1: Write the failing tests**

- `invalidateSequenceTrackQueries` calls `queryClient.invalidateQueries` with both keys (spy on a real `QueryClient`).
- `useTrackQuality` does not fetch with `enabled: false` and fetches `/track-quality` with `enabled: true` (follow the existing `useSequenceTickTags` or `useSequenceTracks` tests for the harness and the fetch mock).

- [ ] **Step 2: Run them to verify they fail**

Run: `cd lightly_studio_view && npm run test:unit -- --run src/lib/components/PointCloudLabelingWorkspace/FrameTimeline/invalidateSequenceTrackQueries.test.ts src/lib/components/PointCloudLabelingWorkspace/TrackQualityPanel`
Expected: FAIL, modules not found.

- [ ] **Step 3: Implement both modules and switch the four call sites**

- [ ] **Step 4: Run the tests, including the existing tests of the four modified hooks**

Run: `cd lightly_studio_view && npm run test:unit -- --run src/lib/components/PointCloudLabelingWorkspace`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lightly_studio_view/src/lib/components/PointCloudLabelingWorkspace
git commit -m "feat: query track quality and refresh it with the tracks"
```

### Task 6: Generic TimeSeriesPlot component

**Files:**
- Create: `lightly_studio_view/src/lib/components/TimeSeriesPlot/types.ts`, `TimeSeriesPlot/buildTimeSeriesOption.ts`, `TimeSeriesPlot/TimeSeriesPlot.svelte`, `TimeSeriesPlot/index.ts`
- Test: `TimeSeriesPlot/buildTimeSeriesOption.test.ts`, `TimeSeriesPlot/TimeSeriesPlot.test.ts`
- Optional: `TimeSeriesPlot/TimeSeriesPlot.stories.svelte` with a track-like example (3 groups) and an IMU-like example (ax/ay/az in one group)

The component knows nothing about tracks, annotations or ticks. No import from `PointCloudLabelingWorkspace` or the generated API client.

**Interfaces:**
- Produces, in `types.ts` (exported from `index.ts`, exactly as in the spec):
  - `TimeSeriesPoint = { x: number; y: number | null }`
  - `TimeSeriesSignal = { id: string; label: string; unit?: string; groupId?: string; points: TimeSeriesPoint[]; threshold?: number }`
  - `TimeSeriesGroup = { id: string; label: string; unit?: string }`
  - `TimeSeriesMarker = { id: string; x: number; xEnd?: number; signalId?: string; label: string; severity?: 'warning' | 'error' }`
- `buildTimeSeriesOption(params: { signals: readonly TimeSeriesSignal[]; groups?: readonly TimeSeriesGroup[]; markers?: readonly TimeSeriesMarker[]; cursorX?: number; formatX?: (x: number) => string }): EChartsOption`, plus `getChartGroups(signals, groups): { id: string; label: string; unit?: string; signalIds: string[] }[]` (the chart layout, exported for tests).
  - Layout: one chart per `groupId` (title/unit from `groups`, falling back to the first signal's label/unit); a signal without `groupId` gets its own chart (id `signal:<id>`, title = its label + unit). Charts in the order of their first signal. One ECharts `grid` + `xAxis` + `yAxis` per chart, all x axes linked (shared `min`/`max` over all points, `axisPointer.link` across all, one `dataZoom` controlling every `xAxisIndex`).
  - Each signal is a `line` series on its chart (`connectNulls: false`, so `null` breaks the line); a legend item only for charts with more than one signal.
  - `threshold` → dashed `markLine` (`yAxis: threshold`) on the signal's series.
  - Point markers (no `xEnd`): one `scatter` series per chart named `markers:<chartId>`; with `signalId` the point's y is that signal's y at the marker's x; without `signalId` it is drawn on every chart as a vertical `markLine` at `x`. Each data item carries `markerId`.
  - Range markers (`xEnd`): `markArea` band from `x` to `xEnd` on every chart.
  - Severity colors: `warning` (default) and `error` from the theme's destructive/warning tokens, like `lib/components/BarChart/buildEchartsOption.ts` reads colors.
  - `cursorX` → vertical `markLine` on every chart (distinct color from markers).
  - `formatX` → x axis labels and tooltip header.
- `TimeSeriesPlot.svelte` props: `{ title: string; signals: TimeSeriesSignal[]; groups?: TimeSeriesGroup[]; markers?: TimeSeriesMarker[]; cursorX?: number; formatX?: (x: number) => string; onMarkerClick?: (marker: TimeSeriesMarker) => void; onXClick?: (x: number) => void; class?: string }`. Inits and disposes ECharts like `lib/components/BarChart/BarChart.svelte`, resizes with its container, height grows with the number of charts. Click on a marker item → `onMarkerClick(marker)` (looked up by `markerId`); click elsewhere in a grid → `onXClick(x)` rounded to the nearest x of the data (`convertFromPixel`). Shows the title above the charts and "No data" when `signals` is empty.

- [ ] **Step 1: Write the failing tests**

```ts
it('puts signals of one group in one chart and others in their own', () => {
    const charts = getChartGroups([sig('ax', 'acc'), sig('ay', 'acc'), sig('speed')], [{ id: 'acc', label: 'Acceleration', unit: 'm/s²' }]);
    expect(charts.map((c) => c.signalIds)).toEqual([['ax', 'ay'], ['speed']]);
    expect(charts[0]).toMatchObject({ label: 'Acceleration', unit: 'm/s²' });
});
it('creates one grid per chart with linked x axes', () => {
    const option = buildTimeSeriesOption({ signals: [sig('a', 'g1'), sig('b', 'g2')] });
    expect(asArray(option.grid)).toHaveLength(2);
    expect(asArray(option.dataZoom)[0].xAxisIndex).toEqual([0, 1]);
});
it('breaks the line at null values', () => { /* series data keeps null, connectNulls false */ });
it('draws a dashed threshold line', () => { /* markLine yAxis === threshold, lineStyle.type 'dashed' */ });
it('places a point marker on its signal line', () => { /* scatter item [x, y of signal at x], markerId */ });
it('draws a range marker as a band on every chart', () => { /* markArea [[{xAxis:x},{xAxis:xEnd}]] on both charts */ });
it('draws the cursor on every chart', () => { /* markLine xAxis === cursorX on each chart */ });
it('shows a legend only for charts with several signals', () => {});
it('formats x labels with formatX', () => {});
```

Component test (mock `echarts` like the existing BarChart test does): renders the title; renders "No data" for no signals; a click event on a marker item calls `onMarkerClick` with that marker.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd lightly_studio_view && npm run test:unit -- --run src/lib/components/TimeSeriesPlot`
Expected: FAIL, modules not found.

- [ ] **Step 3: Implement types, option builder and component**

- [ ] **Step 4: Run the tests to verify they pass**

Run: same as Step 2. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lightly_studio_view/src/lib/components/TimeSeriesPlot
git commit -m "feat: add a generic time series plot"
```

### Task 7: Track quality panel

**Files:**
- Create: `PointCloudLabelingWorkspace/TrackQualityPanel/selectTrackQuality.ts`, `TrackQualityPanel/trackQualityToTimeSeries.ts`, `TrackQualityPanel/TrackQualityPanel.svelte`, `TrackQualityPanel/index.ts`
- Test: `TrackQualityPanel/selectTrackQuality.test.ts`, `TrackQualityPanel/trackQualityToTimeSeries.test.ts`, `TrackQualityPanel/TrackQualityPanel.test.ts`

**Interfaces:**
- Consumes: `TimeSeriesPlot` and its types (Task 6); generated types `TrackQualityView`, `TrackQualityWarningView`, `TrackQualityWarningRule`, `SequenceTrackView`; `WorkspacePanel` (`title`, `onHide`, `actions`, `testId`); `PanelDockToggle` (`dock`, `label`, `onChange`).
- Produces:
  - `type TrackQualitySelection = { kind: 'none' } | { kind: 'untracked' } | { kind: 'track'; track: SequenceTrackView; quality: TrackQualityView | undefined }`
  - `selectTrackQuality(params: { selectedCuboidId: string | null; tracks: readonly SequenceTrackView[]; quality: readonly TrackQualityView[] }): TrackQualitySelection`: the `SequenceTrackView` that has an annotation with `annotation_id === selectedCuboidId`; quality matched by `object_track_id` and `annotation_source_id`.
  - `TRACK_QUALITY_THRESHOLDS = { medianFactor: 3, minValuesForMedian: 3, speedFloorMps: 2, sizeChangeFloorPercent: 10, headingFlipDegrees: 150 }` (mirrors the backend constants).
  - `trackQualityToTimeSeries(params: { track: SequenceTrackView; quality: TrackQualityView }): { signals: TimeSeriesSignal[]; groups: TimeSeriesGroup[]; markers: TimeSeriesMarker[]; targets: Map<string, { seqNumber: number; annotationId: string | null }> }`
    - Signals `speed` (`Speed`, `m/s`, group `speed`), `size_change` (`Size change`, `%`, group `size_change`), `heading_change` (`Heading change`, `°`, group `heading_change`); points `x = seq_number`, `y` = the value (speed may be `null`).
    - Thresholds: speed `max(3 × median, median + 2)`, size `max(3 × median, 10)` (only with at least 3 values), heading always `150`.
    - Markers: one per warning, `id` = `${rule}:${seq_number}`; `speed_spike` → `signalId 'speed'`, `size_change` → `'size_change'`, `heading_flip`/`heading_spike` → `'heading_change'`, `gap` → range `x = seq_number`, `xEnd = end_seq_number`, no `signalId`. Labels: "Speed jump", "Size change", "Heading flip", "Heading jump", "Gap of n frames".
    - `targets` maps each marker id to the tick and the track's annotation at that tick (`null` for a gap).
  - `TrackQualityPanel` props: `{ selection: TrackQualitySelection; currentSeqNumber: number; isLoading: boolean; dock: PanelDock; onDockChange: (dock: PanelDock) => void; onHide: () => void; onSelectTick: (seqNumber: number) => void; onSelectAnnotation: (annotationId: string) => void }`. Marker click → `onSelectTick(target.seqNumber)` then, if any, `onSelectAnnotation(target.annotationId)`; plain x click → `onSelectTick(x)`. `cursorX = currentSeqNumber`, `formatX = (x) => \`Frame ${x + 1}\``.

Copy (fixed):
- Panel title: `Track quality`. Dock label: `track quality`. Test id: `workspace-track-quality-panel`.
- `none`: "Select a cuboid to see its track."
- `untracked`: "The selected cuboid is not part of a track."
- Track with no values: "This track has no drawn cuboids to compare."
- Plot title: `{annotation_label_name} · Track {object_track_number} · {n} warning(s)`.
- `in_world_frame === false`: "Speed is relative to the sensor, because the recording has no world frame."

- [ ] **Step 1: Write the failing tests**

```ts
it('returns none without a selected cuboid', () => {
    expect(selectTrackQuality({ selectedCuboidId: null, tracks, quality })).toEqual({ kind: 'none' });
});
it('returns untracked for a cuboid outside every track', () => {
    expect(selectTrackQuality({ selectedCuboidId: 'other', tracks, quality }).kind).toBe('untracked');
});
it('matches quality by track and annotation source', () => {
    expect(selectTrackQuality({ selectedCuboidId: 'a-pred-3', tracks, quality })).toMatchObject({ kind: 'track', quality: { annotation_source_id: 'pred' } });
});
it('maps values to three grouped signals', () => {
    const { signals } = trackQualityToTimeSeries({ track, quality });
    expect(signals.map((s) => [s.id, s.groupId, s.unit])).toEqual([['speed', 'speed', 'm/s'], ['size_change', 'size_change', '%'], ['heading_change', 'heading_change', '°']]);
});
it('sets the speed threshold at three times the median', () => { /* speeds 10,10,10,40 → threshold 30 */ });
it('sets no median threshold with fewer than three values', () => { /* speed threshold undefined, heading 150 */ });
it('maps a speed spike to a marker on the speed signal with its annotation as target', () => {});
it('maps a gap to a range marker without annotation', () => { /* xEnd, no signalId, target annotationId null */ });
```

Component tests (mock `TimeSeriesPlot` or `echarts`): each empty message for its selection; the plot title with `2 warnings`; the sensor-frame note; the X calls `onHide`; the dock toggle calls `onDockChange('right')` when `dock` is `'bottom'`; a marker click calls `onSelectTick` then `onSelectAnnotation`.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd lightly_studio_view && npm run test:unit -- --run src/lib/components/PointCloudLabelingWorkspace/TrackQualityPanel`
Expected: FAIL (only `useTrackQuality` from Task 5 exists there).

- [ ] **Step 3: Implement selection, adapter and panel**

- [ ] **Step 4: Run the tests to verify they pass**

Run: same as Step 2. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lightly_studio_view/src/lib/components/PointCloudLabelingWorkspace/TrackQualityPanel
git commit -m "feat: add the track quality panel"
```

### Task 8: Panel in the workspace layout

**Files:**
- Modify: `useWorkspacePresentation/useWorkspacePresentation.svelte.ts`, `createWorkspaceController.svelte.ts`, `pointCloudWorkspaceLayoutContext.svelte.ts`, `WorkspaceChrome/WorkspaceChrome.svelte`, `PointCloudWorkspaceMainColumn.svelte`
- Test: `useWorkspacePresentation` tests (existing file or new), `PointCloudLabelingWorkspace.test.ts`

**Interfaces:**
- Consumes: `TrackQualityPanel` and `selectTrackQuality` (Task 7), `useTrackQuality` (Task 5), `useCollapsiblePane`.
- Produces:
  - Presentation: `trackQualityDock: PanelDock` (session key `lightlyStudio_pointCloudTrackQualityDock`, default `'bottom'`), `setTrackQualityDock`.
  - Controller: `trackQualityPane = useCollapsiblePane('lightlyStudio_pointCloudTrackQualityCollapsed')`, returned next to `cameraPane`. Hidden by default: the pane's stored default must be collapsed (add an optional `defaultCollapsed = false` parameter to `useCollapsiblePane` and pass `true`).
  - Layout state: `trackQualityDock`, `trackQualityCollapsed`, `onTrackQualityDockChange`, `onTrackQualityCollapsedChange`.
  - Header toggle in `WorkspaceChrome`: `{ id: 'trackQuality', label: 'Track quality', icon: Activity, isActive: !trackQualityPane.collapsed }`, toggled with `trackQualityPane.toggle()`.
- Layout in `PointCloudWorkspaceMainColumn.svelte`: an outer `PaneGroup` (`horizontal` when `trackQualityDock === 'right'`, else `vertical`) wrapping the existing scene + camera strip `PaneGroup` as its first pane, and a collapsible Track quality pane (`collapsedSize={0}`, `bind:this={trackQualityPane.pane}`) as its second. The `FrameTimeline` stays outside both groups.
- Wiring: `useTrackQuality({ datasetId, sequenceId, enabled: !layout.trackQualityCollapsed })`; `selectTrackQuality({ selectedCuboidId: layout.selectedCuboidId, tracks: tracksQuery data, quality: trackQuality data })`; panel props `currentSeqNumber = layout.workspace.currentTick`, `onSelectTick = layout.onSelectTick`, `onSelectAnnotation = layout.onSelect`.

- [ ] **Step 1: Write the failing tests**

- Presentation: `trackQualityDock` defaults to `'bottom'` and `setTrackQualityDock('right')` persists it.
- Workspace: the Track quality panel is hidden by default and no `/track-quality` request is made; the "Track quality" header toggle shows the panel and triggers the request; the X hides it again.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd lightly_studio_view && npm run test:unit -- --run src/lib/components/PointCloudLabelingWorkspace/useWorkspacePresentation src/lib/components/PointCloudLabelingWorkspace/PointCloudLabelingWorkspace.test.ts`
Expected: FAIL

- [ ] **Step 3: Implement the state, the toggle and the nested layout**

- [ ] **Step 4: Run the whole workspace test folder**

Run: `cd lightly_studio_view && npm run test:unit -- --run src/lib/components/PointCloudLabelingWorkspace`
Expected: PASS, including the existing camera strip and layout tests.

- [ ] **Step 5: Commit**

```bash
git add lightly_studio_view/src/lib/components/PointCloudLabelingWorkspace
git commit -m "feat: show the track quality panel in the 3D workspace"
```

### Task 9: Warning markers on the timeline

**Files:**
- Modify: `FrameTimeline/FrameTimeline.svelte`, `FrameTimeline/TrackTimelineRows/TrackTimelineRows.svelte`, `FrameTimeline/TrackTimelineRows/TrackTimelineRow/TrackTimelineRow.svelte`, `PointCloudWorkspaceMainColumn.svelte`
- Test: `FrameTimeline/TrackTimelineRows/TrackTimelineRows.test.ts`

**Interfaces:**
- Consumes: `TrackQualityView` data from Task 8's query in the main column.
- Produces:
  - `FrameTimeline` prop `trackWarnings?: readonly TrackQualityView[]` (default `[]`), passed to `TrackTimelineRows`, which gives each `TrackTimelineRow` the `warnings` of the view with the same `object_track_id` and `annotation_source_id`.
  - `TrackTimelineRow` props `warnings?: readonly TrackQualityWarningView[]` and `onSelectWarning?: (warning: TrackQualityWarningView) => void`. A ▲ button per non-gap warning at its tick and a red span for a `gap` from `seq_number` to `end_seq_number`, positioned with the row's `TimelineLane` viewport. Accessible name / title: `Track quality warning: {rule text}, frame {seq_number + 1}`.
  - The main column passes `trackWarnings` only while the panel shows (else `[]`). `onSelectWarning` calls `layout.onSelectTick(warning.seq_number)`, then `layout.onSelect` with the track's annotation at that tick from the `SequenceTrackView`; a `gap` has no annotation there, so it only jumps and keeps the current selection.

- [ ] **Step 1: Write the failing tests**

- A row with a `speed_spike` warning at tick 4 renders one marker titled `Track quality warning: speed jump, frame 5`.
- A `gap` warning renders a span, not a ▲.
- Without `trackWarnings` no marker renders.
- Clicking a marker calls `onSelectWarning` with that warning.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd lightly_studio_view && npm run test:unit -- --run src/lib/components/PointCloudLabelingWorkspace/FrameTimeline`
Expected: FAIL

- [ ] **Step 3: Implement the props and markers**

Rule text: `speed_spike` "speed jump", `size_change` "size change", `heading_flip` "heading flip", `heading_spike` "heading jump", `gap` "gap".

- [ ] **Step 4: Run the tests to verify they pass**

Run: same as Step 2. Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add lightly_studio_view/src/lib/components/PointCloudLabelingWorkspace
git commit -m "feat: mark track quality warnings on the timeline"
```

### Task 10: Changelog and full checks

**Files:**
- Modify: `CHANGELOG.md` (Unreleased, "Added")

- [ ] **Step 1: Add the entry** following the changelog skill, e.g. "Added a Track quality panel to the 3D annotation workspace that charts the speed, size change and heading change of a track and marks implausible values."

- [ ] **Step 2: Run all checks**

Run: `cd lightly_studio && make static-checks && uv run pytest tests/services/object_track_service tests/services/recording_service tests/api/routes/mcap_sequences` and `cd lightly_studio_view && make static-checks && npm run test:unit -- --run src/lib/components/PointCloudLabelingWorkspace`
Expected: all pass.

- [ ] **Step 3: Commit**

```bash
git add CHANGELOG.md
git commit -m "docs: add the track quality panel to the changelog"
```
