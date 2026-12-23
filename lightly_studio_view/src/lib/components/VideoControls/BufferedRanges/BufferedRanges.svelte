<script lang="ts">
    /** Lighter bars on the scrubber track for the spans the browser has downloaded. */
    import { toTrackPercent, type BufferedRange } from '../VideoControls.helpers';

    interface BufferedRangesProps {
        ranges: BufferedRange[];
        durationS: number;
    }

    let { ranges, durationS }: BufferedRangesProps = $props();

    // A seek ahead starts a new download, so all ranges show, not only the one at the playhead.
    const visibleRanges = $derived(durationS > 0 ? ranges : []);
</script>

{#each visibleRanges as range (range.startS)}
    {@const startPercent = toTrackPercent(range.startS, durationS)}
    <div
        class="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-white/40"
        style:left={`${startPercent}%`}
        style:width={`${toTrackPercent(range.endS, durationS) - startPercent}%`}
        data-testid="buffered-range"
    ></div>
{/each}
