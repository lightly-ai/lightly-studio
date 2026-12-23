import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import UseVideoPlaybackHarness from './UseVideoPlaybackHarness.test.svelte';
import type { useVideoPlayback } from './useVideoPlayback.svelte';
import { readVolumePreference, writeVolumePreference } from './volumePreference';

type Playback = ReturnType<typeof useVideoPlayback>;

/** Give a jsdom media element the properties the hook reads. */
function stubMediaProps(
    el: HTMLVideoElement,
    props: { paused?: boolean; muted?: boolean; duration?: number }
) {
    for (const [key, value] of Object.entries(props)) {
        Object.defineProperty(el, key, { value, configurable: true, writable: true });
    }
    el.play = vi.fn().mockResolvedValue(undefined);
    el.pause = vi.fn();
}

/** Build a `TimeRanges` from `[start, end]` pairs in seconds. */
function fakeTimeRanges(spans: [number, number][]): TimeRanges {
    return {
        length: spans.length,
        start: (index: number) => spans[index][0],
        end: (index: number) => spans[index][1]
    };
}

interface RenderOptions {
    startTimeS?: number | null;
    src?: string;
    regionEl?: HTMLDivElement | null;
    initialMuted?: boolean;
}

describe('useVideoPlayback', () => {
    let videoEl: HTMLVideoElement;

    beforeEach(() => {
        localStorage.clear();
        videoEl = document.createElement('video');
        stubMediaProps(videoEl, { paused: true, muted: false });
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    const renderHook = (options: RenderOptions = {}): Playback => {
        let result: Playback | undefined;
        render(UseVideoPlaybackHarness, {
            videoEl,
            regionEl: options.regionEl ?? null,
            src: options.src ?? 'video.mp4',
            // Default to null so the start-time effect stays inert unless a test opts in.
            startTimeS: options.startTimeS ?? null,
            initialMuted: options.initialMuted,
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

    it('mirrors play and pause events', () => {
        const playback = renderHook();
        expect(playback.isPlaying).toBe(false);

        // The hook reads `el.paused`, mirroring whatever the element reports.
        Object.defineProperty(videoEl, 'paused', { value: false, configurable: true });
        flushSync(() => videoEl.dispatchEvent(new Event('play')));
        expect(playback.isPlaying).toBe(true);

        Object.defineProperty(videoEl, 'paused', { value: true, configurable: true });
        flushSync(() => videoEl.dispatchEvent(new Event('pause')));
        expect(playback.isPlaying).toBe(false);
    });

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

    it('mirrors the volume and the muted state on volumechange', () => {
        const playback = renderHook({ initialMuted: false });
        expect(playback.isMuted).toBe(false);

        videoEl.volume = 0.4;
        videoEl.muted = true;
        flushSync(() => videoEl.dispatchEvent(new Event('volumechange')));
        expect(playback.volume).toBe(0.4);
        expect(playback.isMuted).toBe(true);
    });

    it('starts at full volume with the initial muted state when nothing is saved', () => {
        const playback = renderHook({ initialMuted: true });

        expect(videoEl.volume).toBe(1);
        expect(videoEl.muted).toBe(true);
        expect(playback.isMuted).toBe(true);
    });

    it('applies the saved volume and muted state to the element', () => {
        writeVolumePreference({ volume: 0.3, isMuted: false });
        const playback = renderHook({ initialMuted: true });

        expect(videoEl.volume).toBe(0.3);
        expect(videoEl.muted).toBe(false);
        expect(playback.volume).toBe(0.3);
    });

    it('setVolume unmutes above 0, mutes at 0, and saves the result', () => {
        const playback = renderHook({ initialMuted: true });

        playback.setVolume(0.6);
        expect(videoEl.volume).toBe(0.6);
        expect(videoEl.muted).toBe(false);

        playback.setVolume(0);
        expect(videoEl.muted).toBe(true);
        expect(readVolumePreference({ volume: 1, isMuted: false })).toEqual({
            volume: 0,
            isMuted: true
        });
    });

    it('mirrors the playback rate on ratechange', () => {
        const playback = renderHook();
        expect(playback.playbackRate).toBe(1);

        videoEl.playbackRate = 2;
        flushSync(() => videoEl.dispatchEvent(new Event('ratechange')));
        expect(playback.playbackRate).toBe(2);
    });

    it('mirrors the buffered ranges on progress', () => {
        const playback = renderHook();
        expect(playback.bufferedRanges).toEqual([]);

        Object.defineProperty(videoEl, 'buffered', {
            value: fakeTimeRanges([
                [0, 4],
                [10, 12]
            ]),
            configurable: true
        });
        flushSync(() => videoEl.dispatchEvent(new Event('progress')));
        expect(playback.bufferedRanges).toEqual([
            { startS: 0, endS: 4 },
            { startS: 10, endS: 12 }
        ]);
    });

    it('clears the buffered ranges when the source is emptied', () => {
        const playback = renderHook();
        Object.defineProperty(videoEl, 'buffered', {
            value: fakeTimeRanges([[0, 4]]),
            configurable: true
        });
        flushSync(() => videoEl.dispatchEvent(new Event('progress')));
        expect(playback.bufferedRanges).toHaveLength(1);

        Object.defineProperty(videoEl, 'buffered', {
            value: fakeTimeRanges([]),
            configurable: true
        });
        flushSync(() => videoEl.dispatchEvent(new Event('emptied')));
        expect(playback.bufferedRanges).toEqual([]);
    });

    it('setPlaybackRate sets the current and the default rate', () => {
        const playback = renderHook();
        flushSync(() => playback.setPlaybackRate(1.5));

        expect(videoEl.playbackRate).toBe(1.5);
        // The media load algorithm resets playbackRate to defaultPlaybackRate.
        expect(videoEl.defaultPlaybackRate).toBe(1.5);
        expect(playback.playbackRate).toBe(1.5);
    });

    it('seekTo sets the element time and mirrors it immediately', () => {
        const playback = renderHook();
        flushSync(() => playback.seekTo(7));
        expect(videoEl.currentTime).toBe(7);
        expect(playback.currentTimeS).toBe(7);
    });

    it('togglePlay plays when paused and pauses when playing', () => {
        const playback = renderHook();

        playback.togglePlay();
        expect(videoEl.play).toHaveBeenCalledOnce();

        Object.defineProperty(videoEl, 'paused', { value: false, configurable: true });
        playback.togglePlay();
        expect(videoEl.pause).toHaveBeenCalledOnce();
    });

    it('toggleMute flips the element muted flag and saves it', () => {
        const playback = renderHook({ initialMuted: false });

        playback.toggleMute();
        expect(videoEl.muted).toBe(true);

        playback.toggleMute();
        expect(videoEl.muted).toBe(false);
        expect(readVolumePreference({ volume: 0, isMuted: true })).toEqual({
            volume: 1,
            isMuted: false
        });
    });

    it('toggleMute at volume 0 unmutes at half volume', () => {
        const playback = renderHook();
        playback.setVolume(0);

        playback.toggleMute();
        expect(videoEl.muted).toBe(false);
        expect(videoEl.volume).toBe(0.5);
    });

    it('applies the start time once metadata is available', () => {
        const playback = renderHook({ startTimeS: 12 });

        Object.defineProperty(videoEl, 'duration', { value: 30, configurable: true });
        flushSync(() => videoEl.dispatchEvent(new Event('loadedmetadata')));

        expect(videoEl.currentTime).toBe(12);
        expect(playback.currentTimeS).toBe(12);
        expect(playback.durationS).toBe(30);
    });

    it('toggleFullscreen requests fullscreen on the region element', () => {
        const regionEl = document.createElement('div');
        const requestFullscreen = vi.fn().mockResolvedValue(undefined);
        regionEl.requestFullscreen = requestFullscreen;

        const playback = renderHook({ regionEl });
        playback.toggleFullscreen();

        expect(requestFullscreen).toHaveBeenCalledOnce();
    });
});
