export { default as ExtensionSlot } from './ExtensionSlot/ExtensionSlot.svelte';
export type {
    NavigationHrefs,
    SceneUpdateScope,
    SequenceWorkspaceProps,
    SlotProps,
    SlotRegistry,
    WrapSlotComponentProps
} from './slots';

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
export { Segment, Typography, SelectClassDialog } from '$lib/components';
export { useSelectClassDialog, useDeleteAnnotation } from '$lib/hooks';
export { useReversibleActions } from '$lib/hooks/useReversibleActions';
export { assignActionLanes, getActionColors, cn, type TimelineAction } from '$lib/utils';
