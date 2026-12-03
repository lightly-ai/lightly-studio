interface UseVideoPlaybackParams {
    /** The video element being followed. */
    getVideoEl: () => HTMLVideoElement | null;
    /** The media URL; playback resets when it changes. */
    getSrc: () => string;
    /** Start time for the current source; `null` waits (e.g. for a deep-link timestamp). */
    getStartTimeS: () => number | null;
}

/**
 * Applies the start time of a `<video>` element and mirrors its current time and duration
 * into reactive fields, for UI outside the player such as the event timeline.
 */
export function useVideoPlayback({ getVideoEl, getSrc, getStartTimeS }: UseVideoPlaybackParams) {
    let currentTimeS = $state(0);
    let durationS = $state(0);

    // Apply the start time when the source (or start time) changes. An explicit
    // start time avoids racing a reset-to-0 against deep-link seeks.
    $effect(() => {
        const el = getVideoEl();
        const src = getSrc();
        const startTimeS = getStartTimeS();
        if (!el || !src || startTimeS === null) return;

        el.pause();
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

        syncTime();
        syncDuration();

        el.addEventListener('timeupdate', syncTime);
        el.addEventListener('seeked', syncTime);
        el.addEventListener('loadedmetadata', syncDuration);
        el.addEventListener('durationchange', syncDuration);

        return () => {
            el.removeEventListener('timeupdate', syncTime);
            el.removeEventListener('seeked', syncTime);
            el.removeEventListener('loadedmetadata', syncDuration);
            el.removeEventListener('durationchange', syncDuration);
        };
    });

    function seekTo(timeS: number) {
        const el = getVideoEl();
        if (!el) return;
        el.currentTime = timeS;
        currentTimeS = timeS;
    }

    return {
        get currentTimeS() {
            return currentTimeS;
        },
        get durationS() {
            return durationS;
        },
        seekTo
    };
}
