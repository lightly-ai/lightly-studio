/** Speed label in the style of YouTube and the Chrome player: "Normal" for 1, else the number. */
export function formatPlaybackRate(rate: number): string {
    return rate === 1 ? 'Normal' : String(rate);
}

/**
 * Sets the speed labels of a `<media-playback-rate-radio-group>`.
 *
 * `formatRate` is a plain property without a setter, so Svelte would pass it as a string
 * attribute. Use this function as an attachment instead.
 */
export function applyPlaybackRateLabels(rateGroup: Element): void {
    Object.assign(rateGroup, { formatRate: formatPlaybackRate });
}
