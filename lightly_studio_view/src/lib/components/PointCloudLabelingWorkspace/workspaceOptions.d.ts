import type { UiViewName } from '$lib/utils';
import type { WorkspaceCrumb } from './types';

/** `push` adds a browser history entry, `replace` updates the current one. */
export type HistoryMode = 'push' | 'replace';

/** Route inputs and host callbacks used to initialize a labeling workspace. */
export interface WorkspaceOptions {
    /** Dataset the labeled point-cloud sequence belongs to. */
    datasetId: string;
    /** GROUP collection containing the point cloud annotation sources. */
    annotationSourceCollectionId?: string;
    /**
     * Collection the header's edit, plugin and settings actions apply to. Without it the
     * header shows only the breadcrumb, camera strip and fullscreen buttons.
     */
    collectionId?: string;
    /** MCAP sequence being labeled, used to resolve per-tick camera frames. */
    sequenceId: string;
    /** 1-based tick to open on (from the route hash); defaults to the first frame. */
    tickNumber?: number;
    /** Reports the active tick as a 1-based number for route synchronization. */
    onTickChange?: (tickNumber: number) => void;
    /** Takes part in the UI activity events as this view, through the scene, cameras and timeline. */
    activityView?: UiViewName;
    /** Reports when frame playback starts or stops. */
    onPlayingChange?: (isPlaying: boolean) => void;
    /** Camera shown in the enlarged camera dialog, or undefined when it is closed. */
    openCamera?: string;
    /**
     * Reports the open camera for route synchronization; `push` adds a history entry. Without it,
     * the workspace keeps the open camera itself and ignores `openCamera`.
     */
    onOpenCameraChange?: (camera: string | undefined, historyMode: HistoryMode) => void;
    /** Opens the previous sequence; the timeline control is disabled when absent. */
    onPreviousSequence?: () => void;
    /** Opens the next sequence; the timeline control is disabled when absent. */
    onNextSequence?: () => void;
    /** Dataset -> collection -> sample path of the point cloud being labeled. */
    sourcePath?: readonly WorkspaceCrumb[];
    /** Optional status override for tests and stories. */
    status?: 'unsupported' | 'empty' | 'error';
    /** Number of ticks to prefetch from the active tick forward. */
    prefetchTickCount?: number;
    /** Retries loading after a recoverable workspace error. */
    onRetry?: () => void;
}
