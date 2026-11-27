# Track quality panel in the 3D annotation workspace

## Intent

People doing QA on existing 3D annotations (often added from a vendor) need to find cuboid
tracks that cannot be physically right: speed jumps, cuboids that change size mid-track,
heading flips, and gaps. Today they scrub the whole sequence to find them.

The workspace computes per-tick values for each track, shows them as graphs in a "Track
quality" panel, and marks spikes. Clicking a spike jumps to that tick. The reviewer fixes the
cuboid, the values are computed again, and the warning goes away.

## Goals

- A backend endpoint that computes, for every track of a sequence, per-tick speed, size change
  and heading change, and a list of warnings.
- A hideable, movable **Track quality** panel built like the orthographic views panel: shows
  the graphs of the selected cuboid's track, with spikes marked; clicking a spike jumps there.
- ▲ markers on the track rows of the timeline at ticks with a warning, while the panel shows.
- Values and warnings update after a cuboid of the track is edited, created or deleted.

## Non-goals

- Storing warnings, or marking a warning as checked / dismissed. A warning stays until the
  cuboid is fixed.
- Thresholds the user can edit, or limits per annotation class.
- Filtering sequences or samples by warnings.
- Tracks in the 2D video views.

## Anti-goals

- Slower timeline loading: the track list endpoint and its query stay unchanged.
- Requests while the panel is hidden. Turning the panel off turns the feature off.
- Noise on parked or slow objects: tiny absolute changes must not be flagged as spikes.

## Approaches

- **A. Separate endpoint (picked).** `GET .../mcap_sequences/{sequence_id}/track_quality`
  returns values and warnings for all tracks. Fetched only while the panel shows. Keeps the
  cost off the timeline and the rules in one testable Python module.
- **B. Add values to the track list response.** No new route, but every timeline load would
  pay for the world-frame mapping, also with the panel closed. Rejected: the feature must be
  separate so it can be disabled.
- **C. Compute in the browser.** Rejected: speed needs world-frame poses for every tick, and
  only the backend has the transforms of the whole sequence.

Panel placement:

- **Own slot with own dock (picked).** Independent of the orthographic views; at the bottom it
  sits directly above the timeline. Costs a nested `PaneGroup` in the main column.
- **Share the orthographic views' slot.** Less layout work, but both move together, so Track
  quality cannot be at the bottom while the orthographic views are on the right.
- **Section in the Details side panel.** Least work, but not movable.
- **Graph strip inside the timeline / warning list.** Mockups A and C; B (side panel with three
  stacked charts) was preferred.

Plot component:

- **Generic grouped `TimeSeriesPlot` (picked).** Signals, groups and markers, no track
  knowledge; related signals (e.g. IMU ax/ay/az) can share a chart later.
- **Generic stacked plot, one chart per signal.** Simpler now, but related signals could not
  be compared on one axis; grouping would be added later anyway.
- **Track-specific chart component.** Rejected: not reusable for time series.

## Design

### What is checked

- One series per track and annotation source, in one sequence. Annotation sources are never
  mixed.
- Only stored cuboids (`Cuboid3DAnnotationTable.interpolated == False`) give values.
  Interpolated cuboids are smooth by construction, so they are skipped for values. They count
  as present for gap detection.
- Values are computed between consecutive stored cuboids `a` → `b` of the track and attached
  to tick `b`. The first stored cuboid has no values.

### Values

- **Speed (m/s):** distance between the cuboid centers in the world frame, divided by the
  time between the two ticks (`SampleSequenceLinkTable.timestamp_ns`). World frame via
  `world_poses.load_world_poses` and `WorldPoses.map_pose`, like
  `object_track_service/interpolate_cuboids.py` (`_WorldFrame`, `_load_world`).
  If the sequence has no transforms, or a frame cannot be mapped, use the stored frame and
  set `in_world_frame = False` on the track, so the panel can say "speed relative to sensor".
  If a timestamp is missing, speed is `None` for that tick.
- **Size change (%):** largest relative change of length, width or height:
  `max(|b.d - a.d| / a.d)` over the three dimensions.
- **Heading change (°):** absolute yaw difference in the world frame, wrapped to [0, 180].
  Yaw is taken from the stored quaternion with z up. (Builder's call.)
- If any of a track's cuboids cannot be mapped to the world frame, the whole track uses the
  stored frame and `in_world_frame = False`, so one series never mixes frames. (Builder's call.)

### Warnings

Each warning has a `rule`, `seq_number`, `end_seq_number` (same as `seq_number` except for
gaps) and `value`. Rules, with default constants in one module:

| Rule | Flagged when |
|---|---|
| `speed_spike` | speed > 3 × the track's median speed **and** speed − median > 2 m/s |
| `size_change` | size change > 3 × the track's median size change **and** > 10 % |
| `heading_flip` | heading change ≥ 150° (always, no median needed) |
| `heading_spike` | heading change > 3 × median **and** > 20°, below 150° |
| `gap` | more than 5 consecutive ticks inside the track with no cuboid at all |

- Medians are taken over the track's own values. With fewer than 3 values, the median rules
  are skipped and only `heading_flip` and `gap` apply.
- The absolute floors (2 m/s, 10 %, 20°) keep parked and slow objects from being flagged.
- The values are plain constants (no settings UI); the builder may tune them on real data.

### Backend

- Pure functions for values and rules in a new module (e.g.
  `services/object_track_service/track_quality.py`), unit-tested without a database.
- A service function `get_track_quality(session, dataset_id, sequence_id, annotation_source_id)`
  that loads the cuboids per track (reuse `mcap_sequence_track_resolver` /
  `annotation_resolver.get_cuboids_by_object_track_ids`, `sequence_resolver` links) and loads
  `WorldPoses` once for the sequence's time range. Returns `None` if the sequence is not in the
  dataset (route raises `NotFoundError`, like `get_sequence_tracks`).
- Route in `api/routes/mcap_sequences/get_track_quality.py`, next to `get_sequence_tracks.py`,
  with the optional `annotation_source_id` query parameter.
- Response models in `models/mcap_sequence_tracks.py` or a sibling module:
  `TrackQualityListView { tracks: [TrackQualityView] }`,
  `TrackQualityView { object_track_id, annotation_source_id, in_world_frame,
  values: [TrackQualityTickView { seq_number, speed_mps, size_change_percent,
  heading_change_degrees }], warnings: [TrackQualityWarningView] }`.
- Regenerate the frontend client.

### Frontend

- **Placement (decided): its own slot with its own dock, independent of the orthographic views
  and the camera strip.** In `PointCloudWorkspaceMainColumn.svelte`, wrap the existing
  `PaneGroup` (3D scene + camera strip) in an outer `PaneGroup` whose direction follows
  `trackQualityDock`; Track quality is the outer group's second, collapsible pane.
  - Dock `right`: Track quality sits right of the scene and camera strip, full column height
    above the timeline.
  - Dock `bottom`: Track quality sits under the scene and camera strip, directly above the
    timeline.
  - The timeline stays outside both groups, as today.
  ```
  dock right                              dock bottom
  ┌ scene ┬ ortho ┬ Track quality ┐      ┌ scene ──────┬ ortho ┐
  ├ camera strip ─┤               │      ├ camera strip ───────┤
  │               │               │      ├ Track quality ───── ┤
  ├ timeline ─────┴───────────────┤      ├ timeline ───────────┤
  ```
- **Panel behavior:** built like the camera strip pane (collapsible paneforge `Pane` with
  `collapsedSize={0}`, collapsed state and dock in `useWorkspacePresentation`, exposed through
  the layout context next to `cameraStripDock` / `onCameraStripDockChange`). Header via
  `WorkspacePanelHeader` with an X and a `PanelDockToggle`; a toggle in
  `WorkspaceLayoutToggles`. Shown state and dock remembered with
  `lightlyStudio_pointCloud*` storage keys, using the same storage as the camera strip.
  Hidden by default.
- **Content:** panel title "Track quality". With a selected cuboid, a `TimeSeriesPlot` (below)
  for the selected cuboid's annotation source: plot title with class, track number and warning
  count; three signals (speed, size change, heading change), each in its own group, so three
  stacked charts; dashed thresholds; warnings as markers; gaps as range markers; the current
  tick as the cursor. Without a selected cuboid: "Select a cuboid to see its track." With no
  stored values: say so. `in_world_frame == False`: note that speed is relative to the sensor.
- **Adapter:** all track knowledge lives in `TrackQualityPanel/` (e.g.
  `trackQualityToTimeSeries.ts`): it turns a `TrackQualityView` into signals, groups and
  markers (marker `id` maps back to the warning and its annotation). `TimeSeriesPlot` never
  sees a track.

### Generic `TimeSeriesPlot` component (decided)

A reusable plot in `lightly_studio_view/src/lib/components/TimeSeriesPlot/`, next to
`BarChart` and `Histogram`, with nothing track-specific, so it can later show recorded time
series (IMU, odometry, ...). Built on ECharts.

**Grouped layout (decided, option B of the mockups):** signals with the same `groupId` share
one chart with a legend and one y axis; each group is one chart; groups are stacked in the
order of their first signal. A signal without `groupId` gets its own chart. All charts share
the x axis, the cursor, hover tooltip and zoom.

Inputs:

```ts
type TimeSeriesPoint = { x: number; y: number | null };   // null breaks the line
type TimeSeriesSignal = {
    id: string; label: string; unit?: string; groupId?: string;
    points: TimeSeriesPoint[];
    threshold?: number;                                   // dashed line in the signal's color
};
type TimeSeriesGroup = { id: string; label: string; unit?: string }; // chart title + y unit
type TimeSeriesMarker = {
    id: string; x: number; xEnd?: number;                 // xEnd → a range band
    signalId?: string;                                    // on that line; absent → all charts
    label: string; severity?: 'warning' | 'error';
};
props: {
    title: string; signals: TimeSeriesSignal[]; groups?: TimeSeriesGroup[];
    markers?: TimeSeriesMarker[]; cursorX?: number;
    formatX?: (x: number) => string;                      // "Frame 12" today, "3.2 s" later
    onMarkerClick?: (marker: TimeSeriesMarker) => void;
    onXClick?: (x: number) => void;                       // click in a chart → jump there
}
```

- A point marker with `signalId` sits on that signal's line at its `x`; a range marker
  (`xEnd`) is a band across every chart of the plot.
- For the track panel, `x` is the tick's `seq_number` and `formatX` shows "Frame n" (1-based).
- Implementation (e.g. one ECharts instance with one grid per group, linked axes) is the
  builder's choice; the option building is a pure, unit-tested function.
- **Jump:** clicking a red point or a ▲ marker navigates to that tick through the existing
  tick navigation (`usePointCloudTickNavigation`) and keeps the cuboid of that track selected.
- **Timeline markers:** while the panel shows, `TrackTimelineRow` draws ▲ at warning ticks
  (gaps as a red span). Hidden panel: no markers.
- **Query:** `useTrackQuality` with TanStack Query, `enabled` only while the panel shows
  (like `useSequenceTickTags` with `enabled: tagTracksPanel.visible`).
  Track quality must refresh on every change that refreshes the track list. Cuboid edits,
  creates, deletes and track changes already call `refreshTracks()` in
  `useWorkspaceEditing.svelte.ts` (cuboid edits via the `onUpdated` passed to
  `useUpdateCuboidAnnotation`); `useStartSequenceTrack`, `useExtendSequenceTrack` and
  `useDeleteSequenceTrack` invalidate the tracks query themselves. Make every one of these
  also invalidate the track quality query: preferably in one place, e.g. a shared helper that
  invalidates both keys, or a track quality key nested under the sequence tracks key so the
  existing invalidations cover it.
- **Charts:** the generic `TimeSeriesPlot` above, on `echarts` (already a dependency).

### Wording

- UI text uses "annotation", "annotation class", "annotation source" (glossary skill).
- Changelog entry under Unreleased.

## Left to the builder

- Exact constants after a look at real data; chart library; pane sizes and icons.
- Warning wording in the UI, e.g. "Speed jump: 41 m/s (track median 9 m/s)".
- Test split: unit tests for the pure rules, service tests with
  `tests/services/object_track_service/helpers.py`, a route test, and frontend component and
  hook tests.
