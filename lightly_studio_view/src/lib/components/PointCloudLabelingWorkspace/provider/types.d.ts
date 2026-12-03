import type { ChannelSummaryView, TickView } from '$lib/api/lightly_studio_local/types.gen';
import type { useTickDetails } from '$lib/hooks/useTickDetails/useTickDetails';
import type { useCloudPointFrame } from '$lib/hooks/useCloudPointFrame/useCloudPointFrame.svelte';

/** Lifecycle of the workspace as a whole; drives which shell state is rendered. */
export type WorkspaceStatus = 'loading' | 'unsupported' | 'empty' | 'error' | 'ready';

/**
 * Shared data and playback state for the point-cloud labeling workspace.
 *
 * Fetched once at the root and flows to every pane without prop drilling. Owns the transport
 * position (`currentTick`, `isPlaying`); per-tile fetches stay with their consumers.
 */
export interface PointCloudWorkspaceContext {
    readonly datasetId: string;
    readonly sequenceId: string;
    /** Derived from the summary query; `unsupported` is only ever forced from outside. */
    readonly status: WorkspaceStatus;
    readonly lidarChannels: ChannelSummaryView[];
    readonly cameraChannels: ChannelSummaryView[];
    /** Frames the scene can be shown in. Empty until the recording is indexed with some. */
    readonly referenceFrames: readonly { readonly name: string }[];
    /** Frame the point clouds are shown in. Empty when `referenceFrames` is empty. */
    readonly referenceFrameId: string;
    /** Whether the active tick is shown in the sensor frames, because it has no transform. */
    readonly isShowingSensorFrames: boolean;
    /** Sequence sample with its tags, the same ones as in the sequences grid. */
    readonly sequenceSample:
        | {
              readonly sampleId: string;
              readonly collectionId: string;
              readonly tags: { tag_id?: string; name: string }[];
          }
        | undefined;
    /** Re-fetches the sequence sample, e.g. after a tag is added or removed. */
    refetchSequenceSample: () => void;
    /** Shows the point clouds in another of `referenceFrames`. Ignores an unknown frame. */
    selectReferenceFrame: (frameId: string) => void;
    /** Details for the active tick, used to resolve channel payloads. */
    readonly tickDetails: ReturnType<typeof useTickDetails>['tickDetails'];
    /** Whether `tickDetails` shows cached details that an edit invalidated and that load again. */
    readonly isTickDetailsOutdated: boolean;
    /** Combined point cloud for all lidar channels in the active tick. */
    readonly cloudPointFrame: ReturnType<typeof useCloudPointFrame>['query'];
    readonly ticks: TickView[];
    readonly currentTick: number;
    readonly isPlaying: boolean;
    readonly playbackIntervalMs: number;
    goToFrame: (seqNumber: number) => void;
    goToPreviousFrame: () => void;
    goToNextFrame: () => void;
    togglePlayback: () => void;
    setPlaybackIntervalMs: (intervalMs: number) => void;
    /** Re-fetch the sequence summary, ticks, and active frame after a recoverable error. */
    retry: () => void;
}
