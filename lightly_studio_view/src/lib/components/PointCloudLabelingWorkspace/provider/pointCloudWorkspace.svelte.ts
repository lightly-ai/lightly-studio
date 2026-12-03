import {
    useCloudPointFrame,
    useMcapSequenceSummary,
    useMcapSequenceTicks,
    useTickDetails
} from '$lib/hooks';
import type { TickView } from '$lib/api/lightly_studio_local/types.gen';
import type { PointCloudWorkspaceContext, WorkspaceStatus } from './types';

export type GetInputs = () => {
    datasetId: string;
    sequenceId: string;
    /** 0-based seq number the transport starts on; defaults to the first tick. */
    initialTick?: number;
    /** Selected LiDAR channel IDs; undefined means all channels are shown. */
    selectedLidarChannels?: number[];
    /** Number of ticks to show on either side of the active tick. */
    accumulationRadius?: number;
    /** Ordered sequence tick numbers, used to clamp the accumulation window. */
    accumulationTickNumbers?: number[];
    /** Overrides the summary-derived status; for tests/stories. */
    statusOverride?: 'loading' | 'unsupported' | 'empty' | 'error';
};

type SequenceTicks = ReturnType<typeof useMcapSequenceTicks>['ticks'];
type TickDetailsQuery = ReturnType<typeof useTickDetails>;
type TickDetails = TickDetailsQuery['tickDetails'];
type CloudPointQuery = ReturnType<typeof useCloudPointFrame>['query'];
type CloudPointFrameParams = ReturnType<Parameters<typeof useCloudPointFrame>[0]>;

function createTickDetails(
    getInputs: GetInputs,
    getCurrentTick: () => number,
    getDisplayFrameId: () => string
): TickDetailsQuery {
    return useTickDetails({
        getDatasetId: () => getInputs().datasetId,
        getSequenceId: () => getInputs().sequenceId,
        getSeqNumber: getCurrentTick,
        // The cuboids are mapped to the frame of the point clouds, so that the two align.
        getDisplayFrameId: () => getDisplayFrameId() || undefined
    });
}

function createCloudPointFrameParamsGetter(
    getInputs: GetInputs,
    getCurrentTick: () => number,
    getDisplayFrameId: () => string
): () => CloudPointFrameParams {
    return () => ({
        datasetId: getInputs().datasetId,
        sequenceId: getInputs().sequenceId,
        seqNumber: getCurrentTick(),
        displayFrameId: getDisplayFrameId() || undefined,
        selectedChannelIds: getInputs().selectedLidarChannels,
        accumulationTickNumbers: getAccumulationTickNumbers(getInputs, getCurrentTick)
    });
}

function getAccumulationTickNumbers(getInputs: GetInputs, getCurrentTick: () => number): number[] {
    const { accumulationRadius = 0 } = getInputs();
    if (accumulationRadius <= 0) return [getCurrentTick()];
    const tickNumbers = getInputs().accumulationTickNumbers;
    if (!tickNumbers?.length) return [getCurrentTick()];
    const activeIndex = tickNumbers.indexOf(getCurrentTick());
    if (activeIndex < 0) return [getCurrentTick()];
    return tickNumbers.slice(
        Math.max(0, activeIndex - accumulationRadius),
        activeIndex + accumulationRadius + 1
    );
}

function createRetryHandler(
    refetchSummary: () => unknown,
    refetchTicks: () => unknown,
    tickDetails: TickDetails,
    cloudPointFrame: CloudPointQuery,
    getCloudPointFrameParams: () => CloudPointFrameParams
): () => void {
    return () => {
        void refetchSummary();
        void refetchTicks();
        void tickDetails.refetch();
        const { datasetId, sequenceId, selectedChannelIds } = getCloudPointFrameParams();
        if (datasetId && sequenceId && (selectedChannelIds?.length ?? 1) > 0) {
            void cloudPointFrame.refetch();
        }
    };
}

/**
 * Owns the shared data and playback state for the point-cloud labeling workspace.
 *
 * Fetches the sequence summary and ordered ticks once at the root so they flow to every pane
 * without prop drilling. Owns the transport position (`currentTick`, `isPlaying`) and loads the
 * active tick's point-cloud data. Instantiate via `createPointCloudWorkspaceContext`.
 */
export class PointCloudWorkspace implements PointCloudWorkspaceContext {
    currentTick = $state(0);
    isPlaying = $state(false);
    playbackIntervalMs = $state(100);
    // The first frame is the default. A pick is kept only while it is still in the list, and
    // it is keyed by its source so it resets when the dataset or the sequence changes.
    #pickedReferenceFrame = $state<{ source: string; frameId: string } | null>(null);

    readonly #getInputs: GetInputs;
    readonly #summary: ReturnType<typeof useMcapSequenceSummary>['summary'];
    readonly #sequenceTicks: SequenceTicks;
    readonly tickDetails: TickDetails;
    readonly #tickDetailsQuery: TickDetailsQuery;
    readonly cloudPointFrame: CloudPointQuery;
    readonly retry: () => void;
    readonly refetchSequenceSample: () => void;

    // `$derived` is lazy, so referencing `this.#summary` here is safe — the body runs only when
    // the field is read, by which point the constructor has assigned it.
    readonly status = $derived.by((): WorkspaceStatus => {
        const override = this.#getInputs().statusOverride;
        if (override) return override;
        // `isLoading` (not `isPending`) so the disabled query — no dataset/sequence yet — reads as
        // `empty` rather than a perpetual spinner.
        if (this.#summary.isLoading) return 'loading';
        if (this.#summary.isError) return 'error';
        if (!this.#summary.data || this.#summary.data.lidar_channels.length === 0) return 'empty';
        if (this.#sequenceTicks.isLoading) return 'loading';
        if (this.#sequenceTicks.isError) return 'error';
        return 'ready';
    });

    readonly lidarChannels = $derived.by(() => this.#summary.data?.lidar_channels ?? []);
    readonly cameraChannels = $derived.by(() => this.#summary.data?.camera_channels ?? []);
    readonly referenceFrames = $derived.by(() => this.#summary.data?.reference_frames ?? []);
    readonly sequenceSample = $derived.by(() => {
        const summary = this.#summary.data;
        if (!summary) return undefined;
        return {
            sampleId: this.sequenceId,
            collectionId: summary.collection_id,
            tags: summary.tags
        };
    });
    readonly referenceFrameId = $derived.by(() => {
        const frames = this.referenceFrames;
        const picked = this.#pickedReferenceFrame;
        if (
            picked?.source === `${this.datasetId}/${this.sequenceId}` &&
            frames.some((frame) => frame.name === picked.frameId)
        ) {
            return picked.frameId;
        }
        return frames.find((frame) => frame.name === 'CABIN')?.name ?? frames[0]?.name ?? '';
    });
    // True when a point cloud could not be expressed in the reference frame and stays in its
    // sensor frame.
    readonly isShowingSensorFrames = $derived.by(() => {
        const frames = this.referenceFrames;
        if (frames.length === 0) return false;
        const knownFrameNames = new Set(frames.map((f) => f.name));
        const channels = this.cloudPointFrame.data?.channels ?? [];
        return channels.some((channel) => !knownFrameNames.has(channel.frameId));
    });
    readonly ticks: TickView[] = $derived.by(() => this.#sequenceTicks.data?.ticks ?? []);

    constructor(getInputs: GetInputs) {
        const { summary, refetch } = useMcapSequenceSummary({
            getDatasetId: () => getInputs().datasetId,
            getSequenceId: () => getInputs().sequenceId
        });
        this.#getInputs = getInputs;
        this.#summary = summary;
        this.refetchSequenceSample = () => void refetch();
        const { ticks, refetch: refetchTicks } = useMcapSequenceTicks({
            getDatasetId: () => getInputs().datasetId,
            getSequenceId: () => getInputs().sequenceId
        });
        this.#sequenceTicks = ticks;
        // Read once at construction: this is the starting position, not a reactive binding.
        this.currentTick = getInputs().initialTick ?? 0;
        this.#tickDetailsQuery = createTickDetails(
            getInputs,
            () => this.currentTick,
            () => this.referenceFrameId
        );
        const { tickDetails } = this.#tickDetailsQuery;
        const getCloudPointFrameParams = createCloudPointFrameParamsGetter(
            getInputs,
            () => this.currentTick,
            () => this.referenceFrameId
        );
        const cloudPointFrame = useCloudPointFrame(getCloudPointFrameParams).query;
        this.tickDetails = tickDetails;
        this.cloudPointFrame = cloudPointFrame;
        this.retry = createRetryHandler(
            refetch,
            refetchTicks,
            tickDetails,
            cloudPointFrame,
            getCloudPointFrameParams
        );
    }

    get isTickDetailsOutdated(): boolean {
        return this.#tickDetailsQuery.isOutdated;
    }

    get datasetId(): string {
        return this.#getInputs().datasetId;
    }

    get sequenceId(): string {
        return this.#getInputs().sequenceId;
    }

    selectReferenceFrame = (frameId: string): void => {
        if (this.referenceFrames.some((frame) => frame.name === frameId)) {
            this.#pickedReferenceFrame = {
                source: `${this.datasetId}/${this.sequenceId}`,
                frameId
            };
        }
    };

    goToFrame = (seqNumber: number): void => {
        this.currentTick = seqNumber;
    };

    goToPreviousFrame = (): void => {
        const index = this.ticks.findIndex((tick) => tick.seq_number === this.currentTick);
        if (index > 0) this.currentTick = this.ticks[index - 1].seq_number;
        else if (index === -1) this.currentTick = this.ticks[0]?.seq_number ?? this.currentTick;
    };

    goToNextFrame = (): void => {
        const index = this.ticks.findIndex((tick) => tick.seq_number === this.currentTick);
        if (index === -1) this.currentTick = this.ticks[0]?.seq_number ?? this.currentTick;
        else if (index < this.ticks.length - 1) {
            this.currentTick = this.ticks[index + 1].seq_number;
        }
    };

    togglePlayback = (): void => {
        if (
            !this.isPlaying &&
            this.ticks.length > 0 &&
            this.currentTick === this.ticks.at(-1)?.seq_number
        ) {
            this.currentTick = this.ticks[0].seq_number;
        }
        this.isPlaying = !this.isPlaying;
    };

    setPlaybackIntervalMs = (intervalMs: number): void => {
        this.playbackIntervalMs = intervalMs;
    };
}
