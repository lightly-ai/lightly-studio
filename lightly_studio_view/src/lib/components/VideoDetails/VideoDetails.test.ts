import { describe, it, expect, vi, beforeEach, onTestFinished } from 'vitest';
import { render } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { writable, get, type Writable } from 'svelte/store';
import type { FrameView, VideoView } from '#lib/api/lightly_studio_local/index.ts';
import { useVideoFrames } from '#lib/hooks/useVideoFrames/useVideoFrames.ts';
import { capturedProps, resetCapturedProps } from './VideoDetailsStub.test.svelte';

// VideoDetails wires many heavy children together; stub them all so the test
// exercises only the frame-loading and deep-link handoff logic it owns.
vi.mock('#lib/components/index.ts', async () => {
    const stub = (await import('./VideoDetailsStub.test.svelte')).default;
    const playerStub = (await import('./VideoDetailsPlayerStub.test.svelte')).default;
    return {
        Card: stub,
        CardContent: stub,
        MetadataSegment: stub,
        SegmentTags: stub,
        VideoDetailsNavigation: stub,
        VideoFrameDetails: stub,
        VideoPlayer: playerStub,
        SidePanelToggleButton: stub
    };
});
vi.mock('../VideoSampleMetadata/VideoSampleMetadata.svelte', async () => ({
    default: (await import('./VideoDetailsStub.test.svelte')).default
}));
vi.mock(
    '../SampleDetails/SampleDetailsCaptionsSegment/SampleDetailsCaptionSegment.svelte',
    async () => ({
        default: (await import('./VideoDetailsStub.test.svelte')).default
    })
);
vi.mock(
    '../SampleDetails/SampleDetailsClassificationSegment/SampleDetailsClassificationSegment.svelte',
    async () => ({
        default: (await import('./VideoDetailsStub.test.svelte')).default
    })
);
vi.mock('../VideoFrameAnnotationItem/VideoFrameAnnotationItem.svelte', async () => ({
    default: (await import('./VideoDetailsStub.test.svelte')).default
}));

// The resolved media URL is irrelevant here; avoid the env dependency it needs.
vi.mock('#lib/utils/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/utils/index.ts')>()),
    getDetailVideoURLById: () => 'http://mock-url.com/video.mp4'
}));

vi.mock('#lib/hooks/useVideoFrames/useVideoFrames.ts', () => ({ useVideoFrames: vi.fn() }));
vi.mock('#lib/hooks/useVideoFrameAnnotations/useVideoFrameAnnotations.ts', () => ({
    useVideoFrameAnnotations: vi.fn(() => new Map())
}));
// Event editing/adding needs a QueryClient; stub the annotation hooks so the
// test runs without a QueryClientProvider.
vi.mock('#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts', () => ({
    useUpdateAnnotationsMutation: vi.fn(() => ({ updateAnnotations: vi.fn() }))
}));
vi.mock('#lib/hooks/useCreateAnnotation/useCreateAnnotation.ts', () => ({
    useCreateAnnotation: vi.fn(() => ({ createAnnotation: vi.fn() }))
}));
vi.mock('#lib/hooks/useCreateLabel/useCreateLabel.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/hooks/useCreateLabel/useCreateLabel.ts')>()),
    useCreateLabel: vi.fn(() => ({ createLabel: vi.fn() }))
}));
vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: vi.fn(() => ({ data: [] }))
}));
vi.mock('#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts', () => ({
    useDeleteAnnotation: vi.fn(() => ({ deleteAnnotation: vi.fn() }))
}));

import VideoDetails from './VideoDetails.svelte';

const FPS = 30;

const video = {
    sample_id: 'video-1',
    width: 1920,
    height: 1080,
    fps: FPS,
    sample: { sample_id: 'sample-1', tags: [], captions: [], metadata_dict: {} }
} as unknown as VideoView;

let currentFrame: Writable<FrameView | undefined>;
let loadFrameByPlaybackTime: ReturnType<typeof vi.fn>;
let loadFramesFromFrameNumber: ReturnType<typeof vi.fn>;

/** The most recent `startTimeS` VideoDetails handed to the VideoPlayer stub. */
function lastStartTimeS(): unknown {
    return capturedProps.filter((props) => 'startTimeS' in props).at(-1)?.startTimeS;
}

function renderDetails(frameNumber?: number) {
    return render(VideoDetails, {
        props: { video, datasetId: 'dataset-1', onVideoUpdate: vi.fn(), frameNumber }
    });
}

describe('VideoDetails', () => {
    beforeEach(() => {
        resetCapturedProps();
        currentFrame = writable<FrameView | undefined>(undefined);
        loadFrameByPlaybackTime = vi.fn().mockResolvedValue(undefined);
        loadFramesFromFrameNumber = vi.fn().mockResolvedValue(undefined);
        vi.mocked(useVideoFrames).mockReturnValue({
            currentFrame,
            frames: writable<FrameView[]>([]),
            playbackTime: writable(0),
            loading: false,
            reachedEnd: false,
            loadFrameByPlaybackTime,
            loadFramesFromFrameNumber,
            loadFrames: vi.fn()
        } as unknown as ReturnType<typeof useVideoFrames>);
    });

    it('loads the first frame by playback time when no frame is deep-linked', () => {
        renderDetails(undefined);
        flushSync();

        expect(loadFrameByPlaybackTime).toHaveBeenCalledWith(0, FPS);
        expect(loadFramesFromFrameNumber).not.toHaveBeenCalled();
        // Without a deep link, playback starts at the beginning.
        expect(lastStartTimeS()).toBe(0);
    });

    it('seeks to the deep-linked frame number on mount', () => {
        renderDetails(42);
        flushSync();

        expect(loadFramesFromFrameNumber).toHaveBeenCalledWith(42);
        expect(loadFrameByPlaybackTime).not.toHaveBeenCalled();
        // Start time waits (null) until the deep-linked frame resolves.
        expect(lastStartTimeS()).toBeNull();
    });

    it('hands the deep-linked frame timestamp to the player once it resolves', () => {
        renderDetails(42);
        flushSync();
        expect(lastStartTimeS()).toBeNull();

        // The matching frame arrives; its timestamp (+2ms nudge) becomes the start.
        flushSync(() =>
            currentFrame.set({
                frame_number: 42,
                frame_timestamp_s: 1,
                sample: {}
            } as unknown as FrameView)
        );

        expect(lastStartTimeS()).toBe(1.002);
    });

    it('ignores frames that do not match the deep-linked frame number', () => {
        renderDetails(42);
        flushSync();

        flushSync(() =>
            currentFrame.set({
                frame_number: 7,
                frame_timestamp_s: 3,
                sample: {}
            } as unknown as FrameView)
        );

        // A non-matching frame must not resolve the start time.
        expect(lastStartTimeS()).toBeNull();
    });

    it('changes tags in the collection of the video, not in the root collection', () => {
        const groupVideo = {
            ...video,
            sample: { ...video.sample, collection_id: 'video-collection-1' }
        } as unknown as VideoView;

        render(VideoDetails, {
            props: { video: groupVideo, datasetId: 'dataset-1', onVideoUpdate: vi.fn() }
        });
        flushSync();

        const tagProps = capturedProps.find((props) => 'tags' in props);
        expect(tagProps?.collectionId).toBe('video-collection-1');
    });

    it('does not reinitialize the frame controller when the same video is re-fetched', () => {
        const { rerender } = render(VideoDetails, {
            props: { video, datasetId: 'dataset-1', onVideoUpdate: vi.fn(), frameNumber: undefined }
        });
        flushSync();

        // Seed the current frame as if playback has started.
        flushSync(() =>
            currentFrame.set({
                frame_number: 5,
                frame_timestamp_s: 0.5,
                sample: {}
            } as unknown as FrameView)
        );

        const callsBefore = vi.mocked(useVideoFrames).mock.calls.length;

        // Simulate a same-video refetch: parent produces a new VideoView object with the same sample_id.
        const refetchedVideo = { ...video } as unknown as VideoView;
        rerender({
            video: refetchedVideo,
            datasetId: 'dataset-1',
            onVideoUpdate: vi.fn(),
            frameNumber: undefined
        });
        flushSync();

        // The controller must not be recreated on a same-ID prop update.
        expect(vi.mocked(useVideoFrames).mock.calls.length).toBe(callsBefore);
        // The current frame must still be set — the overlay stays initialized.
        expect(get(currentFrame)).toBeDefined();
    });

    it('draws the frame annotations over the video at the size of the video', () => {
        const videoRect = new DOMRect(0, 0, 640, 360);
        const rectSpy = vi
            .spyOn(HTMLVideoElement.prototype, 'getBoundingClientRect')
            .mockReturnValue(videoRect);
        onTestFinished(() => rectSpy.mockRestore());
        const frame = {
            frame_number: 0,
            frame_timestamp_s: 0,
            width: 1920,
            height: 1080,
            sample: {}
        } as unknown as FrameView;

        renderDetails(undefined);
        flushSync(() => currentFrame.set(frame));

        const annotationProps = capturedProps.filter((props) => 'sampleWidth' in props).at(-1);
        expect(annotationProps).toMatchObject({
            width: 640,
            height: 360,
            sample: frame,
            sampleWidth: 1920,
            sampleHeight: 1080
        });
    });
});
