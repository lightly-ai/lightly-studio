<script lang="ts">
    import { Pane, PaneGroup, PaneResizer } from 'paneforge';
    import { cn } from '$lib/utils';
    import CameraProjectionStrip from './CameraProjectionStrip/CameraProjectionStrip.svelte';
    import FrameTimeline from './FrameTimeline/FrameTimeline.svelte';
    import PointCloudWorkspaceScene from './PointCloudWorkspaceScene/PointCloudWorkspaceScene.svelte';
    import {
        usePointCloudWorkspaceLayoutContext,
        useWorkspaceControllerContext
    } from './pointCloudWorkspaceLayoutContext.svelte';
    import { useTickDetails, useTickCameraFrames } from '$lib/hooks';
    import { useCameraRgbColors, provideCameraRgbColors } from './useCameraRgbColors';
    import type {
        SequenceTrackView,
        TrackQualityWarningView
    } from '$lib/api/lightly_studio_local/types.gen';
    import { useSequenceTracks } from './FrameTimeline/useSequenceTracks.svelte';
    import { useSequenceTickTags } from './FrameTimeline/useSequenceTickTags.svelte';
    import { TrackQualityPanel, selectTrackQuality, useTrackQuality } from './TrackQualityPanel';
    import { EgoMotionPanel, useEgoMotion } from './EgoMotionPanel';

    const { cameraPane, trackQualityPane, egoMotionPane, objectTracksPanel, tagTracksPanel } =
        useWorkspaceControllerContext();
    const getLayout = usePointCloudWorkspaceLayoutContext();
    const layout = $derived(getLayout());
    const cameraStripIsRight = $derived(layout.cameraStripDock === 'right');
    const trackQualityIsRight = $derived(layout.trackQualityDock === 'right');
    const egoMotionIsRight = $derived(layout.egoMotionDock === 'right');
    const tracksQuery = useSequenceTracks(() => ({
        datasetId: layout.datasetId,
        sequenceId: layout.sequenceId,
        displayFrameId: layout.workspace.referenceFrameId || undefined
    }));
    const trackQuality = useTrackQuality(() => ({
        datasetId: layout.datasetId,
        sequenceId: layout.sequenceId,
        enabled: !layout.trackQualityCollapsed
    }));
    const egoMotion = useEgoMotion(() => ({
        datasetId: layout.datasetId,
        sequenceId: layout.sequenceId,
        enabled: !layout.egoMotionCollapsed
    }));
    const trackQualitySelection = $derived(
        selectTrackQuality({
            selectedCuboidId: layout.selectedCuboidId,
            tracks: tracksQuery.query.data?.tracks ?? [],
            quality: trackQuality.query.data?.tracks ?? []
        })
    );
    const trackWarnings = $derived(
        layout.trackQualityCollapsed ? [] : (trackQuality.query.data?.tracks ?? [])
    );
    // A gap has no annotation at its tick, so it only jumps and keeps the current selection.
    const selectTrackWarning = (track: SequenceTrackView, warning: TrackQualityWarningView) => {
        layout.onSelectTick(warning.seq_number);
        const annotation = track.annotations.find(
            ({ seq_number }) => seq_number === warning.seq_number
        );
        if (annotation) layout.onSelect(annotation.annotation_id);
    };
    const tickTagsQuery = useSequenceTickTags(() => ({
        datasetId: layout.datasetId,
        sequenceId: layout.sequenceId,
        enabled: tagTracksPanel.visible
    }));

    // Only an untracked cuboid of the loaded tick can start a track, and only while editing.
    const startableCuboidId = $derived.by(() => {
        if (!layout.isEditingMode) return null;
        const cuboid = layout.snapshotAnnotations.find(
            ({ sample_id }) => sample_id === layout.selectedCuboidId
        );
        return cuboid?.cuboid_3d_details && !cuboid.object_track_id ? cuboid.sample_id : null;
    });

    const { tickDetails } = useTickDetails({
        getDatasetId: () => layout.datasetId,
        getSequenceId: () => layout.sequenceId,
        getSeqNumber: () => layout.workspace.currentTick,
        getDisplayFrameId: () => layout.workspace.referenceFrameId || undefined
    });
    const { query: cameraFrames } = useTickCameraFrames(() => ({
        datasetId: layout.datasetId,
        sequenceId: layout.sequenceId,
        seqNumber: layout.workspace.currentTick,
        displayFrameId: layout.workspace.referenceFrameId || undefined
    }));

    const cameraPairs = $derived(
        layout.workspace.isShowingSensorFrames
            ? []
            : layout.workspace.cameraChannels
                  .filter((ch) => layout.selectedCameraChannelIds.includes(ch.channel_id))
                  .flatMap((ch) => {
                      const projection =
                          tickDetails.data?.camera_channels[ch.group_component_name]?.projection;
                      const blob = cameraFrames.data?.[ch.channel_id];
                      return projection && blob ? [{ projection, blob }] : [];
                  })
    );

    const cameraRgb = useCameraRgbColors({
        getBatch: () => layout.sceneFrame?.batch,
        getColorMode: () => layout.colorMode,
        getCameraPairs: () => cameraPairs
    });

    provideCameraRgbColors(() => cameraRgb.colors);
</script>

{#snippet paneResizer(isBetweenColumns: boolean, isHidden: boolean)}
    <PaneResizer
        class={cn(
            'group relative flex items-center justify-center bg-card transition-colors hover:bg-card',
            isBetweenColumns ? 'w-2 cursor-col-resize' : 'h-2 cursor-row-resize',
            isHidden && 'hidden'
        )}
    >
        <div
            class={cn(
                'flex gap-0.5 opacity-40 transition-opacity group-hover:opacity-100',
                isBetweenColumns && 'flex-col'
            )}
        >
            <span class="size-1 rounded-full bg-muted-foreground"></span>
            <span class="size-1 rounded-full bg-muted-foreground"></span>
            <span class="size-1 rounded-full bg-muted-foreground"></span>
        </div>
    </PaneResizer>
{/snippet}

<PaneGroup direction={egoMotionIsRight ? 'horizontal' : 'vertical'} class="min-h-0 flex-1">
    <Pane defaultSize={75} minSize={30} class="min-h-0">
        <PaneGroup direction={trackQualityIsRight ? 'horizontal' : 'vertical'} class="min-h-0">
            <Pane defaultSize={70} minSize={30} class="min-h-0">
                <PaneGroup
                    direction={cameraStripIsRight ? 'horizontal' : 'vertical'}
                    class="min-h-0"
                >
                    <Pane defaultSize={62} minSize={30} class="min-h-0">
                        <div class="flex h-full min-h-0 flex-col">
                            <PointCloudWorkspaceScene />
                        </div>
                    </Pane>
                    {@render paneResizer(cameraStripIsRight, layout.cameraStripCollapsed)}
                    <Pane
                        bind:this={cameraPane.pane}
                        defaultSize={26}
                        minSize={12}
                        collapsedSize={0}
                        maxSize={45}
                        collapsible
                        onCollapse={() => layout.onCameraStripCollapsedChange(true)}
                        onExpand={() => layout.onCameraStripCollapsedChange(false)}
                        class="min-h-0"
                    >
                        {#if !layout.cameraStripCollapsed}
                            <CameraProjectionStrip
                                datasetId={layout.datasetId}
                                sequenceId={layout.sequenceId}
                                cameraChannels={layout.workspace.cameraChannels}
                                seqNumber={layout.workspace.currentTick}
                                displayFrameId={layout.workspace.referenceFrameId}
                                selectedChannelIds={layout.selectedCameraChannelIds}
                                batch={layout.cameraBatch}
                                annotations={layout.snapshotAnnotations.filter(
                                    (annotation) => !layout.isTickAnnotationHidden(annotation)
                                )}
                                annotationClasses={layout.annotationClasses}
                                canProject={!layout.workspace.isShowingSensorFrames}
                                onPlaybackToggle={layout.onPlayToggle}
                                onHide={cameraPane.toggle}
                                dock={layout.cameraStripDock}
                                onDockChange={layout.onCameraStripDockChange}
                                onToggleCameraChannel={layout.onToggleCameraChannel}
                                onSetCameraChannels={layout.onSetCameraChannels}
                                openCamera={layout.openCamera}
                                onOpenCameraChange={layout.onOpenCameraChange}
                            />
                        {/if}
                    </Pane>
                </PaneGroup>
            </Pane>
            {@render paneResizer(trackQualityIsRight, layout.trackQualityCollapsed)}
            <Pane
                bind:this={trackQualityPane.pane}
                defaultSize={30}
                minSize={15}
                collapsedSize={0}
                maxSize={60}
                collapsible
                onCollapse={() => layout.onTrackQualityCollapsedChange(true)}
                onExpand={() => layout.onTrackQualityCollapsedChange(false)}
                class="min-h-0"
            >
                {#if !layout.trackQualityCollapsed}
                    <TrackQualityPanel
                        selection={trackQualitySelection}
                        currentSeqNumber={layout.workspace.currentTick}
                        isLoading={trackQuality.query.isPending}
                        isError={trackQuality.query.isError}
                        dock={layout.trackQualityDock}
                        onDockChange={layout.onTrackQualityDockChange}
                        onHide={trackQualityPane.toggle}
                        onSelectTick={layout.onSelectTick}
                        onSelectAnnotation={layout.onSelect}
                    />
                {/if}
            </Pane>
        </PaneGroup>
    </Pane>
    {@render paneResizer(egoMotionIsRight, layout.egoMotionCollapsed)}
    <Pane
        bind:this={egoMotionPane.pane}
        defaultSize={25}
        minSize={15}
        collapsedSize={0}
        maxSize={60}
        collapsible
        onCollapse={() => layout.onEgoMotionCollapsedChange(true)}
        onExpand={() => layout.onEgoMotionCollapsedChange(false)}
        class="min-h-0"
    >
        {#if !layout.egoMotionCollapsed}
            <EgoMotionPanel
                egoMotion={egoMotion.query.data}
                currentSeqNumber={layout.workspace.currentTick}
                isLoading={egoMotion.query.isPending}
                isError={egoMotion.query.isError}
                dock={layout.egoMotionDock}
                onDockChange={layout.onEgoMotionDockChange}
                onHide={egoMotionPane.toggle}
                onSelectTick={layout.onSelectTick}
            />
        {/if}
    </Pane>
</PaneGroup>

<div class="flex-none">
    <FrameTimeline
        ticks={layout.workspace.ticks}
        tracks={tracksQuery.query.data?.tracks ?? []}
        {trackWarnings}
        onSelectWarning={selectTrackWarning}
        selectedAnnotationId={layout.selectedCuboidId}
        currentTick={layout.workspace.currentTick}
        isPlaying={layout.workspace.isPlaying}
        playbackIntervalMs={layout.workspace.playbackIntervalMs}
        bufferEntireSequence={layout.bufferEntireSequence}
        onBufferEntireSequenceChange={layout.onBufferEntireSequenceChange}
        bufferedRanges={layout.bufferedRanges}
        bufferStatus={layout.bufferStatus}
        onPreviousFrame={layout.onPreviousFrame}
        onNextFrame={layout.onNextFrame}
        onPlayToggle={layout.onPlayToggle}
        onPlaybackIntervalChange={layout.onPlaybackIntervalChange}
        onSelectTick={layout.onSelectTick}
        onSelectAnnotation={layout.onSelect}
        onAddTrack={layout.isEditingMode ? layout.onToggleAddTrack : undefined}
        isAddingTrack={layout.isAddingTrack}
        sequenceId={layout.sequenceId}
        onDeleteTrack={layout.isEditingMode
            ? async (track) => {
                  const deleted = await layout.onDeleteTrack({
                      trackId: track.object_track_id,
                      annotationSourceId: track.annotation_source_id,
                      annotationIds: track.annotations.map(({ annotation_id }) => annotation_id)
                  });
                  if (!deleted) throw new Error('Track not deleted');
              }
            : undefined}
        onExtendTrack={layout.isEditingMode
            ? (track, startSeqNumber, endSeqNumber) =>
                  layout.onExtendTrack({
                      trackId: track.object_track_id,
                      annotationSourceId: track.annotation_source_id,
                      startSeqNumber,
                      endSeqNumber
                  })
            : undefined}
        onStartTrack={startableCuboidId ? () => layout.onStartTrack(startableCuboidId) : undefined}
        onSeekStart={layout.onSeekStart}
        onSeekEnd={layout.onSeekEnd}
        onPreviousSequence={layout.onPreviousSequence}
        onNextSequence={layout.onNextSequence}
        showObjectTracks={objectTracksPanel.visible}
        onHideObjectTracks={objectTracksPanel.toggle}
        showFrameTags={tagTracksPanel.visible}
        onHideFrameTags={tagTracksPanel.toggle}
        frameTags={tickTagsQuery.query.data?.tags ?? []}
    />
</div>
