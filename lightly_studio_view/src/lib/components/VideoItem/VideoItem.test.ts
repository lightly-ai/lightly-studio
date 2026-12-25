import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';
import { getAllFrames, type VideoView } from '#lib/api/lightly_studio_local/index.ts';
import VideoItem from './VideoItem.svelte';

vi.mock('#lib/api/lightly_studio_local/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/index.ts')>()),
    getAllFrames: vi.fn()
}));
vi.mock('../Video/Video.svelte', async () => ({
    default: (await import('./VideoMock.test.svelte')).default
}));
vi.mock('../VideoFrameAnnotationItem/VideoFrameAnnotationItem.svelte', async () => ({
    default: (await import('./EmptyMock.test.svelte')).default
}));
vi.mock('#lib/components/SampleClassificationPills/SampleClassificationPills.svelte', async () => ({
    default: (await import('./EmptyMock.test.svelte')).default
}));
vi.mock('$app/env/public', () => ({ PUBLIC_VIDEOS_MEDIA_URL: '/videos/media' }));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$app/state', () => ({ page: { params: {} } }));

const baseVideo = {
    sample_id: 'video-1',
    width: 320,
    height: 240,
    frame: null,
    sample: { captions: [], annotations: [] }
} as unknown as VideoView;

describe('VideoItem', () => {
    it('shows the formatted order value on the tile', () => {
        render(VideoItem, { props: { video: { ...baseVideo, order_value: 0.75 }, size: 100 } });
        expect(screen.getByText('0.75')).toBeInTheDocument();
    });

    it('falls back to the similarity score when there is no order value', () => {
        render(VideoItem, {
            props: { video: { ...baseVideo, similarity_score: 0.884 }, size: 100 }
        });
        expect(screen.getByText('0.88')).toBeInTheDocument();
    });

    describe('frame loading on hover', () => {
        const HOVER_DELAY_MS = 200;
        const videoWithFrame = {
            ...baseVideo,
            frame: { sample_id: 'frame-0', sample: { collection_id: 'frames-collection' } }
        } as unknown as VideoView;

        const mockFramePage = (frameIds: string[], nextCursor?: number) =>
            vi.mocked(getAllFrames).mockResolvedValueOnce({
                data: { data: frameIds.map((sample_id) => ({ sample_id })), nextCursor }
            } as unknown as Awaited<ReturnType<typeof getAllFrames>>);

        const hoverVideo = async () => {
            await fireEvent.mouseEnter(screen.getByTestId('video'));
            await vi.advanceTimersByTimeAsync(HOVER_DELAY_MS);
        };

        beforeEach(() => {
            vi.useFakeTimers();
            vi.mocked(getAllFrames).mockReset();
            vi.mocked(HTMLMediaElement.prototype.load).mockClear();
        });

        afterEach(() => {
            vi.useRealTimers();
        });

        it('appends the loaded frames and continues from the next cursor', async () => {
            mockFramePage(['frame-1', 'frame-2'], 7);
            mockFramePage([]);
            render(VideoItem, { props: { video: videoWithFrame, size: 100 } });

            await hoverVideo();
            expect(screen.getByTestId('video')).toHaveAttribute('data-frame-count', '3');

            await hoverVideo();
            expect(getAllFrames).toHaveBeenLastCalledWith(
                expect.objectContaining({ query: { cursor: 7, limit: 50 } })
            );
        });

        it('retries the same page after a failed request', async () => {
            vi.mocked(getAllFrames).mockRejectedValueOnce(new Error('Network error'));
            mockFramePage(['frame-1']);
            render(VideoItem, { props: { video: videoWithFrame, size: 100 } });

            const failedRequest = catchNextUnhandledRejection();
            await hoverVideo();
            await expect(failedRequest).resolves.toHaveProperty('message', 'Network error');
            await hoverVideo();

            expect(getAllFrames).toHaveBeenCalledTimes(2);
            expect(getAllFrames).toHaveBeenLastCalledWith(
                expect.objectContaining({ query: { cursor: 0, limit: 50 } })
            );
            expect(screen.getByTestId('video')).toHaveAttribute('data-frame-count', '2');
        });

        it('stops loading after an empty page', async () => {
            mockFramePage([]);
            render(VideoItem, { props: { video: videoWithFrame, size: 100 } });

            await hoverVideo();
            await hoverVideo();

            expect(getAllFrames).toHaveBeenCalledTimes(1);
        });

        it('starts the video load before the frame request finishes', async () => {
            vi.mocked(getAllFrames).mockReturnValueOnce(new Promise<never>(() => {}));
            render(VideoItem, { props: { video: videoWithFrame, size: 100 } });

            await hoverVideo();

            expect(getAllFrames).toHaveBeenCalledTimes(1);
            expect(HTMLMediaElement.prototype.load).toHaveBeenCalledTimes(1);
            expect(screen.getByTestId('video')).toHaveAttribute(
                'src',
                '/videos/media/video-1/preview'
            );
        });

        it('plays the original video in a large tile', async () => {
            vi.mocked(getAllFrames).mockReturnValueOnce(new Promise<never>(() => {}));
            render(VideoItem, { props: { video: videoWithFrame, size: 600 } });

            await hoverVideo();

            expect(screen.getByTestId('video')).toHaveAttribute('src', '/videos/media/video-1');
        });

        it('plays the new source when the tile becomes large during a hover', async () => {
            vi.mocked(getAllFrames).mockReturnValueOnce(new Promise<never>(() => {}));
            const { rerender } = render(VideoItem, { props: { video: videoWithFrame, size: 100 } });
            await hoverVideo();

            await rerender({ size: 600 });
            await vi.advanceTimersByTimeAsync(0);

            expect(screen.getByTestId('video')).toHaveAttribute('src', '/videos/media/video-1');
            expect(HTMLMediaElement.prototype.load).toHaveBeenCalledTimes(2);
        });

        it('does not play the new source after the hover ends', async () => {
            vi.mocked(getAllFrames).mockReturnValueOnce(new Promise<never>(() => {}));
            const { rerender } = render(VideoItem, { props: { video: videoWithFrame, size: 100 } });
            await hoverVideo();
            await fireEvent.mouseLeave(screen.getByTestId('video'));
            vi.mocked(HTMLMediaElement.prototype.load).mockClear();

            await rerender({ size: 600 });
            await vi.advanceTimersByTimeAsync(0);

            expect(HTMLMediaElement.prototype.load).not.toHaveBeenCalled();
        });

        it('plays the preview when the original video fails in a large tile', async () => {
            vi.mocked(getAllFrames).mockReturnValueOnce(new Promise<never>(() => {}));
            render(VideoItem, { props: { video: videoWithFrame, size: 600 } });
            await hoverVideo();

            await fireEvent.error(screen.getByTestId('video'));
            await vi.advanceTimersByTimeAsync(0);

            expect(screen.getByTestId('video')).toHaveAttribute(
                'src',
                '/videos/media/video-1/preview'
            );
            expect(HTMLMediaElement.prototype.load).toHaveBeenCalledTimes(2);
        });

        it('does not load frames for a video without a first frame', async () => {
            render(VideoItem, { props: { video: baseVideo, size: 100 } });

            await hoverVideo();

            expect(getAllFrames).not.toHaveBeenCalled();
        });
    });
});

// No caller awaits the hover timer, so a failed frame request is an unhandled rejection.
// Vitest fails the run on it. This helper replaces the Vitest listeners until the test ends.
const catchNextUnhandledRejection = (): Promise<unknown> => {
    const vitestListeners = process.listeners('unhandledRejection');
    process.removeAllListeners('unhandledRejection');
    onTestFinished(() => {
        process.removeAllListeners('unhandledRejection');
        vitestListeners.forEach((listener) => process.on('unhandledRejection', listener));
    });
    return new Promise((resolve) => process.once('unhandledRejection', resolve));
};
