import { untrack } from 'svelte';
import { toBufferedRanges, type BufferedRange } from '#lib/components/VideoControls/index.ts';
import { readVolumePreference, writeVolumePreference } from './volumePreference';

interface UseVideoPlaybackParams {
    /** The video element being controlled. */
    getVideoEl: () => HTMLVideoElement | null;
    /** The region wrapper used as the fullscreen target. */
    getRegionEl: () => HTMLDivElement | null;
    /** The media URL; playback resets when it changes. */
    getSrc: () => string;
    /** Start time for the current source; `null` waits (e.g. for a deep-link timestamp). */
    getStartTimeS: () => number | null;
    /** Muted state to use until the user chooses a volume. */
    initialMuted?: boolean;
}

// Unmuting at volume 0 would give no sound, so the volume goes back to this level.
const UNMUTE_VOLUME = 0.5;

/**
 * Mirrors a `<video>` element's playback state into reactive fields and exposes
 * intent callbacks for a custom control bar. Listening via native events (rather
 * than owning state) lets the controls compose with handlers on the element.
 */
export function useVideoPlayback({
    getVideoEl,
    getRegionEl,
    getSrc,
    getStartTimeS,
    initialMuted = true
}: UseVideoPlaybackParams) {
    let currentTimeS = $state(0);
    let durationS = $state(0);
    let isPlaying = $state(false);
    const volumePreference = readVolumePreference({ volume: 1, isMuted: initialMuted });
    let volume = $state(volumePreference.volume);
    let isMuted = $state(volumePreference.isMuted);
    let isFullscreen = $state(false);
    let playbackRate = $state(1);
    let bufferedRanges = $state<BufferedRange[]>([]);

    // Apply the start time when the source (or start time) changes. An explicit
    // start time avoids racing a reset-to-0 against deep-link seeks.
    $effect(() => {
        const el = getVideoEl();
        const src = getSrc();
        const startTimeS = getStartTimeS();
        if (!el || !src || startTimeS === null) return;

        el.pause();
        isPlaying = false;
        currentTimeS = startTimeS;
        durationS = 0;

        const applyStartTime = () => {
            el.currentTime = startTimeS;
            currentTimeS = startTimeS;
            if (Number.isFinite(el.duration)) durationS = el.duration;
        };

        el.addEventListener('loadedmetadata', applyStartTime, { once: true });
        if (el.getAttribute('src') === src && el.readyState >= HTMLMediaElement.HAVE_METADATA) {
            applyStartTime();
        }

        return () => el.removeEventListener('loadedmetadata', applyStartTime);
    });

    $effect(() => {
        const el = getVideoEl();
        if (!el) return;

        const syncTime = () => (currentTimeS = el.currentTime);
        const syncDuration = () => {
            if (Number.isFinite(el.duration)) durationS = el.duration;
        };
        const syncPlaying = () => (isPlaying = !el.paused);
        const syncVolume = () => {
            volume = el.volume;
            isMuted = el.muted;
        };
        const syncPlaybackRate = () => (playbackRate = el.playbackRate);
        const syncBuffered = () => (bufferedRanges = toBufferedRanges(el.buffered));

        // Untracked: the element is the source of truth after this, so a volume change must
        // not run this effect again.
        untrack(() => {
            el.volume = volume;
            el.muted = isMuted;
        });

        syncTime();
        syncDuration();
        syncPlaying();
        syncVolume();
        syncPlaybackRate();
        syncBuffered();

        el.addEventListener('timeupdate', syncTime);
        el.addEventListener('seeked', syncTime);
        el.addEventListener('loadedmetadata', syncDuration);
        el.addEventListener('durationchange', syncDuration);
        el.addEventListener('play', syncPlaying);
        el.addEventListener('pause', syncPlaying);
        el.addEventListener('volumechange', syncVolume);
        el.addEventListener('ratechange', syncPlaybackRate);
        // `progress` fires while bytes arrive; `timeupdate` also catches evicted data,
        // and `emptied` clears the ranges when the source changes.
        el.addEventListener('progress', syncBuffered);
        el.addEventListener('timeupdate', syncBuffered);
        el.addEventListener('emptied', syncBuffered);

        return () => {
            el.removeEventListener('timeupdate', syncTime);
            el.removeEventListener('seeked', syncTime);
            el.removeEventListener('loadedmetadata', syncDuration);
            el.removeEventListener('durationchange', syncDuration);
            el.removeEventListener('play', syncPlaying);
            el.removeEventListener('pause', syncPlaying);
            el.removeEventListener('volumechange', syncVolume);
            el.removeEventListener('ratechange', syncPlaybackRate);
            el.removeEventListener('progress', syncBuffered);
            el.removeEventListener('timeupdate', syncBuffered);
            el.removeEventListener('emptied', syncBuffered);
        };
    });

    // Keep the fullscreen flag in sync however it's entered/left.
    $effect(() => {
        if (typeof document === 'undefined') return;
        const syncFullscreen = () => (isFullscreen = document.fullscreenElement === getRegionEl());
        document.addEventListener('fullscreenchange', syncFullscreen);
        return () => document.removeEventListener('fullscreenchange', syncFullscreen);
    });

    function seekTo(timeS: number) {
        const el = getVideoEl();
        if (!el) return;
        el.currentTime = timeS;
        currentTimeS = timeS;
    }

    function togglePlay() {
        const el = getVideoEl();
        if (!el) return;
        if (el.paused) {
            void el.play();
        } else {
            el.pause();
        }
    }

    function setVolume(nextVolume: number) {
        const el = getVideoEl();
        if (!el) return;
        applyVolume(el, nextVolume);
        rememberVolume(el);
    }

    function toggleMute() {
        const el = getVideoEl();
        if (!el) return;
        const isSilent = el.muted || el.volume === 0;
        if (el.volume === 0) el.volume = UNMUTE_VOLUME;
        el.muted = !isSilent;
        rememberVolume(el);
    }

    function setPlaybackRate(rate: number) {
        const el = getVideoEl();
        if (!el) return;
        // The media load algorithm resets playbackRate to defaultPlaybackRate on a new source.
        el.defaultPlaybackRate = rate;
        el.playbackRate = rate;
        playbackRate = rate;
    }

    function toggleFullscreen() {
        if (typeof document === 'undefined') return;
        const regionEl = getRegionEl();
        if (document.fullscreenElement === regionEl) {
            void document.exitFullscreen();
        } else {
            void regionEl?.requestFullscreen();
        }
    }

    return {
        get currentTimeS() {
            return currentTimeS;
        },
        get durationS() {
            return durationS;
        },
        get isPlaying() {
            return isPlaying;
        },
        get volume() {
            return volume;
        },
        get isMuted() {
            return isMuted;
        },
        get isFullscreen() {
            return isFullscreen;
        },
        get playbackRate() {
            return playbackRate;
        },
        get bufferedRanges() {
            return bufferedRanges;
        },
        seekTo,
        togglePlay,
        setVolume,
        toggleMute,
        setPlaybackRate,
        toggleFullscreen
    };
}

/** Sets the volume of `el`. Volume 0 mutes it, a higher volume unmutes it. */
function applyVolume(el: HTMLVideoElement, nextVolume: number) {
    el.volume = nextVolume;
    el.muted = nextVolume === 0;
}

function rememberVolume(el: HTMLVideoElement) {
    writeVolumePreference({ volume: el.volume, isMuted: el.muted });
}
