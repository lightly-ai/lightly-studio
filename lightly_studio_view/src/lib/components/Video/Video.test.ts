import { cleanup, fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { FrameView, VideoView } from '#lib/api/lightly_studio_local/index.ts';
import type { ComponentProps } from 'svelte';
import Video from './Video.svelte';

vi.mock('$app/env/public', () => ({
    PUBLIC_VIDEOS_MEDIA_URL: '/videos/media',
    PUBLIC_VIDEOS_FRAMES_MEDIA_URL: '/frames/media'
}));

const frames = [
    { sample_id: 'frame-0', frame_timestamp_s: 0 },
    { sample_id: 'frame-1', frame_timestamp_s: 1 }
] as unknown as FrameView[];

const TIME_IN_FIRST_FRAME_S = 0.5;
const TIME_IN_SECOND_FRAME_S = 1.5;
const FRAME_CALLBACK_ID = 1;

// jsdom does not implement video frame callbacks.
const requestVideoFrameCallback = vi.fn<HTMLVideoElement['requestVideoFrameCallback']>();
const cancelVideoFrameCallback = vi.fn<HTMLVideoElement['cancelVideoFrameCallback']>();

const defaultProps = {
    video: { sample_id: 'video-1' } as VideoView,
    frames,
    videoEl: null,
    update: vi.fn()
};

const renderVideo = (props: Partial<ComponentProps<typeof Video>> = {}) => {
    const { container } = render(Video, { props: { ...defaultProps, ...props } });
    return container.querySelector('video')!;
};

const setCurrentTime = (videoEl: HTMLVideoElement, currentTime: number) => {
    Object.defineProperty(videoEl, 'currentTime', { value: currentTime, configurable: true });
};

const runVideoFrame = (mediaTime: number) => {
    const [onVideoFrame] = requestVideoFrameCallback.mock.lastCall!;
    onVideoFrame(0, { mediaTime } as VideoFrameCallbackMetadata);
};

describe('Video', () => {
    beforeEach(() => {
        defaultProps.update.mockReset();
        requestVideoFrameCallback.mockReset().mockReturnValue(FRAME_CALLBACK_ID);
        cancelVideoFrameCallback.mockReset();
        Object.assign(HTMLVideoElement.prototype, {
            requestVideoFrameCallback,
            cancelVideoFrameCallback
        });
    });

    afterEach(() => {
        // Unmount before the mocks go away, because the unmount cancels the frame callback.
        cleanup();
        const prototype: Partial<HTMLVideoElement> = HTMLVideoElement.prototype;
        delete prototype.requestVideoFrameCallback;
        delete prototype.cancelVideoFrameCallback;
    });

    it('uses the video media URL as the default source', () => {
        expect(renderVideo()).toHaveAttribute('src', '/videos/media/video-1');
    });

    it('uses the src prop as the source', () => {
        const videoEl = renderVideo({ src: '/videos/media/video-1/preview' });
        expect(videoEl).toHaveAttribute('src', '/videos/media/video-1/preview');
    });

    it('shows the error and calls onerror when the source fails', async () => {
        const onerror = vi.fn();
        const videoEl = renderVideo({ onerror });

        await fireEvent.error(videoEl);

        expect(onerror).toHaveBeenCalledOnce();
        expect(screen.getByRole('status')).toHaveTextContent('Failed to load video source.');
    });

    it('shows the first frame before playback without a frame loop', () => {
        renderVideo();

        expect(defaultProps.update).toHaveBeenCalledExactlyOnceWith(frames[0], 0);
        expect(requestVideoFrameCallback).not.toHaveBeenCalled();
    });

    it('runs the frame loop only while the video plays', async () => {
        const onplay = vi.fn();
        const videoEl = renderVideo({ onplay });

        await fireEvent.play(videoEl);
        expect(requestVideoFrameCallback).toHaveBeenCalledTimes(1);
        expect(onplay).toHaveBeenCalledTimes(1);

        await fireEvent.pause(videoEl);
        expect(cancelVideoFrameCallback).toHaveBeenCalledWith(FRAME_CALLBACK_ID);

        await fireEvent.play(videoEl);
        await fireEvent.ended(videoEl);
        expect(cancelVideoFrameCallback).toHaveBeenCalledTimes(2);
    });

    // A preview clip has fewer frames than the source, and `currentTime` runs ahead between them.
    it('shows the frame that is on screen, not the frame at the current time', async () => {
        const videoEl = renderVideo();
        await fireEvent.play(videoEl);
        defaultProps.update.mockClear();
        setCurrentTime(videoEl, TIME_IN_SECOND_FRAME_S);

        runVideoFrame(TIME_IN_FIRST_FRAME_S);
        expect(defaultProps.update).not.toHaveBeenCalled();

        runVideoFrame(frames[1].frame_timestamp_s);
        expect(defaultProps.update).toHaveBeenCalledExactlyOnceWith(frames[1], 1);
        expect(requestVideoFrameCallback).toHaveBeenCalledTimes(3);
    });

    // A browser fires only `emptied` when the source is removed right after a pause.
    it.each(['pause', 'ended', 'emptied'] as const)(
        'shows the last frame and stops the frame loop on %s',
        async (eventName) => {
            const videoEl = renderVideo();
            await fireEvent.play(videoEl);
            setCurrentTime(videoEl, TIME_IN_SECOND_FRAME_S);

            await fireEvent[eventName](videoEl);

            expect(defaultProps.update).toHaveBeenLastCalledWith(frames[1], 1);
            expect(cancelVideoFrameCallback).toHaveBeenCalledExactlyOnceWith(FRAME_CALLBACK_ID);
        }
    );

    it('shows the frame at the new time after a seek while paused', async () => {
        const onseeked = vi.fn();
        const videoEl = renderVideo({ onseeked });

        setCurrentTime(videoEl, TIME_IN_SECOND_FRAME_S);
        await fireEvent.seeked(videoEl);

        expect(defaultProps.update).toHaveBeenLastCalledWith(frames[1], 1);
        expect(onseeked).toHaveBeenCalledTimes(1);
    });
});
