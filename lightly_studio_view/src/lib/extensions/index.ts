export { default as ExtensionSlot } from './ExtensionSlot/ExtensionSlot.svelte';
export { default as NamedFiltersSlot } from './NamedFiltersSlot/NamedFiltersSlot.svelte';
export { default as SampleGridItemSlot } from './SampleGridItemSlot/SampleGridItemSlot.svelte';
export type {
    NavigationHrefs,
    SceneUpdateScope,
    SequenceWorkspaceProps,
    SlotProps,
    SlotRegistry,
    WrapSlotComponentProps
} from './slots';

// Turns the edit tools of the open sample off and on, for a component in a slot.
export { holdEditLock, type EditLock } from '$lib/hooks';
// Shows the color of a class or annotation source, for a component in a slot.
export { ColorDot } from '$lib/components/SampleDetails/AnnotationCard/ColorDot';

// The surface that other builds may import. The rest of $lib can change without notice.
export { WorkspacePanel } from '$lib/components/PointCloudLabelingWorkspace/WorkspacePanel';
export {
    WorkspaceLayoutToggles,
    type LayoutToggle
} from '$lib/components/PointCloudLabelingWorkspace/WorkspaceLayoutToggles';
export {
    TimelineLane,
    TimelineTickGrid
} from '$lib/components/PointCloudLabelingWorkspace/FrameTimeline/TimelineViewport';
export { Segment, Typography, SelectClassDialog, FormField, Select } from '$lib/components';
export {
    TrackExtendHandles,
    useTrackExtendDrag
} from '$lib/components/PointCloudLabelingWorkspace/FrameTimeline/TrackTimelineRows/TrackTimelineRow';
export { useSelectClassDialog, useDeleteAnnotation } from '$lib/hooks';
export { useReversibleActions } from '$lib/hooks/useReversibleActions';
export { assignActionLanes, getActionColors, cn, type TimelineAction } from '$lib/utils';
