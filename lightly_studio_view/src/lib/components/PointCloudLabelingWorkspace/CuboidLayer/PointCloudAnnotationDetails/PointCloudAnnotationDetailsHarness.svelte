<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import PointCloudAnnotationDetails from './PointCloudAnnotationDetails.svelte';
    import WorkspaceStoryProvider from '#lib/components/PointCloudLabelingWorkspace/WorkspaceStoryProvider/index.ts';

    let {
        annotation,
        annotationSourceName,
        editable,
        pointCount,
        occupiedTrackIds,
        onAnnotationChange,
        onTrackChange
    }: ComponentProps<typeof PointCloudAnnotationDetails> = $props();
</script>

<WorkspaceStoryProvider>
    <PointCloudAnnotationDetails
        {annotation}
        {annotationSourceName}
        {editable}
        {pointCount}
        {occupiedTrackIds}
        {onAnnotationChange}
        {onTrackChange}
    />
</WorkspaceStoryProvider>
