<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import type {
        SequenceTrackView,
        TickTagView,
        TickView
    } from '#lib/api/lightly_studio_local/types.gen.ts';
    import type { SequenceWorkspaceProps } from '#lib/extensions/index.ts';
    import TimelineContent from './TimelineContent/TimelineContent.svelte';
    import TimelineTransportControls from './TimelineTransport/TimelineTransportControls.svelte';
    import TimelineBufferStatus from './TimelineBufferStatus/TimelineBufferStatus.svelte';
    import { setTimelineViewport, useTimelineViewport } from './TimelineViewport';

    interface BufferRange {
        /** Inclusive zero-based index of the first buffered tick. */
        startIndex: number;
        /** Inclusive zero-based index of the last buffered tick. */
        endIndex: number;
    }

    /** Playback controls and annotation tracks for the active recording. */
    interface Props {
        /** Sequence ticks (seq number + anchor timestamp). */
        ticks: TickView[];
        tracks?: SequenceTrackView[];
        selectedAnnotationId?: string | null;
        /** Seq number of the active tick; drives the frame counter and ruler highlight. */
        currentTick: number;
        /** Whether playback is currently running; toggles the play/pause icon. */
        isPlaying: boolean;
        playbackIntervalMs: number;
        /** Whether the complete sequence should be prefetched. */
        bufferEntireSequence: boolean;
        /** Called when the complete-sequence buffering option changes. */
        onBufferEntireSequenceChange: (enabled: boolean) => void;
        /** Inclusive tick-index ranges whose data is ready for playback. */
        bufferedRanges: readonly BufferRange[];
        bufferStatus?: ComponentProps<typeof TimelineBufferStatus>['status'];
        /** Step to the previous frame. */
        onPreviousFrame: () => void;
        /** Step to the next frame. */
        onNextFrame: () => void;
        /** Toggle playback between playing and paused. */
        onPlayToggle: () => void;
        onPlaybackIntervalChange: (intervalMs: number) => void;
        onSelectTick: (seqNumber: number) => void;
        onSelectAnnotation?: (annotationId: string) => void;
        /** Starts a track from the selected cuboid; set only while that is possible. */
        onStartTrack?: () => void;
        /** Arms or cancels adding a new track; set only while editing. */
        onAddTrack?: () => void;
        isAddingTrack?: boolean;
        onDeleteTrack?: (track: SequenceTrackView) => Promise<unknown>;
        /** Whether a track is locked; its row then has no extend and delete controls. */
        isTrackLocked?: (track: SequenceTrackView) => boolean;
        sequenceId?: string;
        onExtendTrack?: (
            track: SequenceTrackView,
            startSeqNumber: number,
            endSeqNumber: number
        ) => void;
        /** Called when the user starts dragging the slider. */
        onSeekStart?: () => void;
        /** Called when the user releases the slider. */
        onSeekEnd?: () => void;
        /** Open the previous sequence; the control is disabled when absent. */
        onPreviousSequence?: () => void;
        /** Open the next sequence; the control is disabled when absent. */
        onNextSequence?: () => void;
        /** Whether the object tracks panel shows. */
        showObjectTracks?: boolean;
        /** Hides the object tracks panel. */
        onHideObjectTracks?: () => void;
        /** Whether the frame tag tracks panel shows. */
        showFrameTags?: boolean;
        /** Hides the frame tag tracks panel. */
        onHideFrameTags?: () => void;
        frameTags?: TickTagView[];
        /** Props for the timeline panel slot; the slot shows nothing without them. */
        sequenceWorkspace?: SequenceWorkspaceProps;
    }

    let {
        ticks,
        tracks = [],
        selectedAnnotationId = null,
        currentTick,
        isPlaying,
        playbackIntervalMs,
        bufferEntireSequence,
        onBufferEntireSequenceChange,
        bufferedRanges,
        bufferStatus,
        onPreviousFrame,
        onNextFrame,
        onPlayToggle,
        onPlaybackIntervalChange,
        onSelectTick,
        onSelectAnnotation = () => {},
        onStartTrack,
        onAddTrack,
        isAddingTrack = false,
        onExtendTrack,
        onDeleteTrack,
        isTrackLocked,
        sequenceId,
        onSeekStart,
        onSeekEnd,
        onPreviousSequence,
        onNextSequence,
        showObjectTracks,
        onHideObjectTracks,
        showFrameTags,
        onHideFrameTags,
        frameTags,
        sequenceWorkspace
    }: Props = $props();

    const viewport = useTimelineViewport(
        () => ticks.length,
        () => ticks.findIndex((tick) => tick.seq_number === currentTick)
    );
    setTimelineViewport(viewport);
    let previousSequenceId: string | undefined;
    $effect(() => {
        if (sequenceId === previousSequenceId) return;
        previousSequenceId = sequenceId;
        viewport.reset();
    });
</script>

<div class="flex shrink-0 flex-col border-t bg-background" data-testid="workspace-frame-timeline">
    <TimelineTransportControls
        {ticks}
        {currentTick}
        {bufferEntireSequence}
        {onBufferEntireSequenceChange}
        {isPlaying}
        {playbackIntervalMs}
        {bufferStatus}
        {onPreviousFrame}
        {onNextFrame}
        {onPlayToggle}
        {onPlaybackIntervalChange}
        {onPreviousSequence}
        {onNextSequence}
    />
    <TimelineContent
        {ticks}
        {tracks}
        {currentTick}
        {selectedAnnotationId}
        {bufferedRanges}
        {onSelectTick}
        {onSelectAnnotation}
        {onStartTrack}
        {onAddTrack}
        {isAddingTrack}
        {onExtendTrack}
        {onDeleteTrack}
        {isTrackLocked}
        {sequenceId}
        {onSeekStart}
        {onSeekEnd}
        {showObjectTracks}
        {onHideObjectTracks}
        {showFrameTags}
        {onHideFrameTags}
        {frameTags}
        {sequenceWorkspace}
    />
</div>
