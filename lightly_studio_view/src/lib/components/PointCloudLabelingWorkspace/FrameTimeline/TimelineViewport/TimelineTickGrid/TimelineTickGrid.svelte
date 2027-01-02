<script lang="ts">
    import { getTimelineViewport } from '../useTimelineViewport.svelte';

    /**
     * Lines between the ticks of a lane, drawn once the visible window is zoomed in far enough
     * to tell the ticks apart. The parent must be positioned.
     */
    interface Props {
        tickCount: number;
    }

    let { tickCount }: Props = $props();

    // With more visible ticks than this, the lines would merge into a solid fill.
    const MAX_VISIBLE_TICKS = 100;
    const TICK_GRID_GRADIENT =
        'linear-gradient(to right, transparent calc(100% - 1px), hsl(var(--border)) 0)';

    const viewport = getTimelineViewport();
</script>

{#if tickCount > 0 && tickCount / viewport.zoom <= MAX_VISIBLE_TICKS}
    <span
        class="pointer-events-none absolute inset-0"
        style:background-image={TICK_GRID_GRADIENT}
        style:background-size={`${100 / tickCount}% 100%`}
        aria-hidden="true"
        data-testid="timeline-tick-grid"
    ></span>
{/if}
