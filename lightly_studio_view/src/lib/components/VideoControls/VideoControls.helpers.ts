/** A span of the video, in seconds, that the browser has downloaded. */
export interface BufferedRange {
    startS: number;
    endS: number;
}

/** Copy the live `TimeRanges` of a media element into plain objects. */
export function toBufferedRanges(timeRanges: TimeRanges): BufferedRange[] {
    return Array.from({ length: timeRanges.length }, (_, index) => ({
        startS: timeRanges.start(index),
        endS: timeRanges.end(index)
    }));
}

/** Clamp a percentage to the 0–100 range. */
export function clampPercent(value: number): number {
    return Math.min(100, Math.max(0, value));
}

const PERCENT_SCALE = 100;

/** Position of a time on the scrubber track, as a percentage in `[0, 100]`. */
export function toTrackPercent(timeS: number, durationS: number): number {
    if (durationS <= 0) return 0;
    return clampPercent((timeS / durationS) * PERCENT_SCALE);
}

/** Map a pointer's x position over the track to a time in `[0, durationS]`. */
export function timeFromClientX(clientX: number, rect: DOMRect, durationS: number): number {
    if (durationS <= 0) return 0;
    const ratio = rect.width > 0 ? (clientX - rect.left) / rect.width : 0;
    return Math.min(durationS, Math.max(0, ratio * durationS));
}
