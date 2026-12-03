import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import UseVideoPlaybackHarness from './UseVideoPlaybackHarness.svelte';
import type { useVideoPlayback } from './useVideoPlayback.svelte';

type Playback = ReturnType<typeof useVideoPlayback>;

interface RenderOptions {
    startTimeS?: number | null;
    src?: string;
}

describe('useVideoPlayback', () => {
    let videoEl: HTMLVideoElement;

    beforeEach(() => {
        videoEl = document.createElement('video');
        videoEl.pause = vi.fn();
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    const renderHook = (options: RenderOptions = {}): Playback => {
        let result: Playback | undefined;
        render(UseVideoPlaybackHarness, {
            videoEl,
            src: options.src ?? 'video.mp4',
            // Default to null so the start-time effect stays inert unless a test opts in.
            startTimeS: options.startTimeS ?? null,
            onReady: (hookResult) => {
                result = hookResult;
            }
        });
        flushSync();

        if (!result) {
            throw new Error('useVideoPlayback harness did not initialize');
        }
        return result;
    };

    it('mirrors the current time on timeupdate and seeked', () => {
        const playback = renderHook();

        videoEl.currentTime = 5;
        flushSync(() => videoEl.dispatchEvent(new Event('timeupdate')));
        expect(playback.currentTimeS).toBe(5);

        videoEl.currentTime = 8;
        flushSync(() => videoEl.dispatchEvent(new Event('seeked')));
        expect(playback.currentTimeS).toBe(8);
    });

    it('mirrors a finite duration and ignores a non-finite one', () => {
        const playback = renderHook();
        expect(playback.durationS).toBe(0);

        Object.defineProperty(videoEl, 'duration', { value: 20, configurable: true });
        flushSync(() => videoEl.dispatchEvent(new Event('durationchange')));
        expect(playback.durationS).toBe(20);

        Object.defineProperty(videoEl, 'duration', { value: NaN, configurable: true });
        flushSync(() => videoEl.dispatchEvent(new Event('durationchange')));
        // Keeps the last known duration rather than resetting to a bogus value.
        expect(playback.durationS).toBe(20);
    });

    it('seekTo sets the element time and mirrors it immediately', () => {
        const playback = renderHook();
        flushSync(() => playback.seekTo(7));
        expect(videoEl.currentTime).toBe(7);
        expect(playback.currentTimeS).toBe(7);
    });

    it('applies the start time once metadata is available', () => {
        const playback = renderHook({ startTimeS: 12 });

        Object.defineProperty(videoEl, 'duration', { value: 30, configurable: true });
        flushSync(() => videoEl.dispatchEvent(new Event('loadedmetadata')));

        expect(videoEl.currentTime).toBe(12);
        expect(playback.currentTimeS).toBe(12);
        expect(playback.durationS).toBe(30);
    });
});
