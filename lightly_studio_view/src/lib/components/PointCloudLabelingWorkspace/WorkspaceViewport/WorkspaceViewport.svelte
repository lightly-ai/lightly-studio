<script lang="ts">
    import type { CameraMode } from '../domain';
    import SceneViewport from '../SceneViewport/SceneViewport.svelte';
    import ToolRail from '../ToolRail/ToolRail.svelte';
    import WorkspaceSceneHeader from '../WorkspaceSceneHeader/WorkspaceSceneHeader.svelte';
    import ViewportExpandButton from '../ViewportExpandButton/ViewportExpandButton.svelte';
    import { usePointCloudWorkspaceLayoutContext } from '../pointCloudWorkspaceLayoutContext.svelte';
    import { CuboidTargetChip } from '../CuboidTargetChip';
    import { useWorkspaceSceneLayout } from '../workspaceSceneLayoutContext.svelte';
    import { EgoRangeNotice, showsEgoRangeNotice } from '../EgoRange';
    /** Identifies one viewport within the shared workspace scene. */
    interface Props {
        /** Camera orientation used by this viewport. */
        cameraMode: CameraMode;
    }
    let { cameraMode }: Props = $props();
    const getLayout = usePointCloudWorkspaceLayoutContext();
    const layout = $derived(getLayout());
    const annotations = $derived(layout.transforms.annotations);
    const visibleCuboids = $derived(
        $annotations.filter((cuboid) => !layout.isCuboidHidden(cuboid))
    );
    const scene = useWorkspaceSceneLayout();
    const labels = { perspective: '3D scene', top: 'Top', side: 'Side', front: 'Front' };
    const egoRangeNoticeReason = $derived(
        showsEgoRangeNotice(cameraMode, scene.expandedProjection)
            ? layout.egoRange?.unavailableReason
            : undefined
    );
    const isCreatingCuboid = $derived(
        layout.effectiveTool === 'create-cuboid' || layout.effectiveTool === 'spray-cuboid'
    );
</script>

<SceneViewport
    batch={layout.sceneFrame?.batch}
    tick={layout.workspace.currentTick}
    colorMode={layout.colorMode}
    pointCloudBounds={layout.sceneFrame?.bounds ?? undefined}
    fitKey={layout.fitKey}
    cuboids={visibleCuboids}
    annotationClasses={layout.annotationClasses}
    annotationSources={layout.annotationSources}
    sourceStyles={layout.sourceStyles}
    transforms={layout.transforms}
    pointSize={layout.pointSize}
    showNavigationHelpers={layout.showNavigationHelpers}
    showActiveBorder={layout.showOrthographicViews}
    selectedAnnotationId={layout.selectedCuboidId}
    hoveredAnnotationId={layout.hoveredCuboidId}
    activeTool={layout.effectiveTool}
    isEditingMode={layout.isEditingMode}
    isCuboidLocked={layout.isCuboidLocked}
    {cameraMode}
    isScaleSource={cameraMode === 'perspective' || scene.expandedProjection === cameraMode}
    onselect={layout.onSelect}
    onhover={(id) => layout.onHover(id)}
    onCreateCuboid={(box) => layout.onCreateCuboid(box, cameraMode !== 'perspective')}
    draftCuboid={layout.draftCuboid}
    onCuboidDraftChange={layout.onCuboidDraftChange}
    spray={layout.spray}
    egoRange={layout.egoRange?.range}
    onPreviousTick={cameraMode === 'perspective' ? layout.onPreviousFrame : undefined}
    onNextTick={cameraMode === 'perspective' ? layout.onNextFrame : undefined}
>
    {#snippet header()}
        {#if cameraMode === 'perspective'}
            <WorkspaceSceneHeader />
            {#if egoRangeNoticeReason}
                <EgoRangeNotice reason={egoRangeNoticeReason} />
            {/if}
            {#if isCreatingCuboid}
                <div class="pointer-events-none flex justify-center pt-2">
                    <CuboidTargetChip
                        targetSource={layout.cuboidTarget.targetSource}
                        needsPick={layout.cuboidTarget.needsPick}
                        blockedReason={layout.cuboidTarget.blockedReason}
                    />
                </div>
            {/if}
        {:else}
            <div class="pointer-events-none flex items-start justify-between px-2 py-1">
                <span class="rounded bg-background/80 px-1.5 py-0.5 text-xs text-muted-foreground">
                    {labels[cameraMode]}
                </span>
                <div class="pointer-events-auto">
                    <ViewportExpandButton
                        expanded={scene.expandedProjection === cameraMode}
                        label={labels[cameraMode]}
                        onToggle={() => scene.toggleExpanded(cameraMode)}
                    />
                </div>
            </div>
            {#if egoRangeNoticeReason}
                <EgoRangeNotice reason={egoRangeNoticeReason} />
            {/if}
        {/if}
    {/snippet}
    {#snippet tools()}
        {#if cameraMode === 'perspective' && layout.isEditingMode}
            <ToolRail activeTool={layout.activeTool} onToolChange={layout.onToolChange} />
        {/if}
    {/snippet}
</SceneViewport>
