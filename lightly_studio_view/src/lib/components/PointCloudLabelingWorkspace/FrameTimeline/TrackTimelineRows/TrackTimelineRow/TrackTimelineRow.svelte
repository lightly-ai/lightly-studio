<script lang="ts">
    import type {
        SequenceTrackView,
        TickView,
        TrackQualityWarningRule,
        TrackQualityWarningView
    } from '$lib/api/lightly_studio_local/types.gen';
    import { getColorByLabel } from '$lib/utils';
    import { TimelineLane, getTimelineViewport } from '../../TimelineViewport';
    import { buildTrackRuns } from '../buildTrackRuns';
    import { getTrackExtent } from '../trackExtension';
    import TrackExtendHandles from './TrackExtendHandles.svelte';
    import { useTrackExtendDrag } from './useTrackExtendDrag.svelte';

    /** One track: its label and the ticks where the scene shows its annotations. */
    interface Props {
        ticks: TickView[];
        track: SequenceTrackView;
        isSelected: boolean;
        onSelectPosition: (event: MouseEvent, track: SequenceTrackView) => void;
        /** Set while editing: shows handles to resize the track's covered tick range. */
        onExtend?: (track: SequenceTrackView, startSeqNumber: number, endSeqNumber: number) => void;
        onExtendStart?: () => void;
        onExtendEnd?: () => void;
        /** Set while editing: asks to delete the track. */
        onRequestDelete?: (track: SequenceTrackView) => void;
        /** Track quality warnings to mark on the row; none are marked by default. */
        warnings?: readonly TrackQualityWarningView[];
        onSelectWarning?: (warning: TrackQualityWarningView) => void;
    }

    let {
        ticks,
        track,
        isSelected,
        onSelectPosition,
        onExtend,
        onExtendStart = () => {},
        onExtendEnd = () => {},
        onRequestDelete,
        warnings = [],
        onSelectWarning
    }: Props = $props();
    let bar = $state<HTMLElement | null>(null);

    const TICK_GRID_GRADIENT =
        'linear-gradient(to right, transparent calc(100% - 1px), hsl(var(--border)) 0)';

    const runs = $derived(buildTrackRuns(ticks, track.annotations));
    const viewport = getTimelineViewport();
    const runTitle = (run: (typeof runs)[number]) => {
        const frames =
            run.startIndex === run.endIndex
                ? `Frame ${run.startIndex + 1}`
                : `Frames ${run.startIndex + 1}–${run.endIndex + 1}`;
        return `${frames} · ${run.interpolated ? 'interpolated' : 'drawn'}`;
    };
    const WARNING_RULE_TEXT: Record<TrackQualityWarningRule, string> = {
        speed_spike: 'speed jump',
        size_change: 'size change',
        heading_flip: 'heading flip',
        heading_spike: 'heading jump',
        gap: 'gap'
    };
    const warningTitle = (warning: TrackQualityWarningView) =>
        `Track quality warning: ${WARNING_RULE_TEXT[warning.rule]}, frame ${warning.seq_number + 1}`;
    const indexBySeqNumber = $derived(
        new Map(ticks.map((tick, index) => [tick.seq_number, index]))
    );
    // A warning whose ticks are not in the tick list has no place on the row.
    const placedWarnings = $derived(
        warnings.flatMap((warning) => {
            const startIndex = indexBySeqNumber.get(warning.seq_number);
            if (startIndex === undefined) return [];
            const endIndex = indexBySeqNumber.get(warning.end_seq_number) ?? startIndex;
            return [{ warning, startIndex, endIndex }];
        })
    );
    const extent = $derived(getTrackExtent(runs));
    const drag = useTrackExtendDrag({
        getTicks: () => ticks,
        getExtent: () => extent,
        getBar: () => bar,
        onStart: () => onExtendStart(),
        onEnd: () => onExtendEnd(),
        onCommit: ({ start, end }) => onExtend?.(track, start, end)
    });
    const label = $derived(
        `${track.annotation_label_name} · Track ${track.object_track_number} · ${track.annotation_source_name}`
    );
</script>

<div class="py-1" data-track-id={track.object_track_id}>
    <!-- The label and the delete button stick to the window edges while the timeline scrolls. -->
    <div class="flex items-center justify-between gap-2 pb-0.5">
        <div
            class="sticky left-3 max-w-xs truncate text-[10px] {isSelected
                ? 'font-semibold text-primary'
                : 'text-muted-foreground'}"
            title={label}
        >
            {label}
        </div>
        {#if onRequestDelete}
            <button
                type="button"
                class="sticky right-3 shrink-0 rounded-sm px-1 text-xs leading-none text-muted-foreground hover:bg-destructive/20 hover:text-destructive"
                aria-label={`Delete ${track.annotation_label_name} track ${track.object_track_number}`}
                title="Delete track"
                onclick={() => onRequestDelete(track)}
            >
                ×
            </button>
        {/if}
    </div>
    <TimelineLane>
        <div class="relative" bind:this={bar} data-testid="track-bar">
            <button
                type="button"
                class="relative block h-4 w-full cursor-pointer overflow-hidden rounded-sm bg-muted/40"
                aria-label={`Select ${track.annotation_label_name} track ${track.object_track_number} position`}
                onclick={(event) => onSelectPosition(event, track)}
            >
                {#each runs as run (run.startIndex)}
                    <span
                        class="absolute inset-y-0"
                        style:left={`${(run.startIndex / ticks.length) * 100}%`}
                        style:width={`${((run.endIndex - run.startIndex + 1) / ticks.length) * 100}%`}
                        style:background-color={getColorByLabel(
                            track.annotation_label_name,
                            (run.interpolated ? 0.3 : 0.75) + (isSelected ? 0.2 : 0)
                        ).color}
                        title={runTitle(run)}
                    ></span>
                {/each}
                {#if ticks.length > 0 && ticks.length / viewport.zoom <= 100}
                    <span
                        class="pointer-events-none absolute inset-0"
                        style:background-image={TICK_GRID_GRADIENT}
                        style:background-size={`${100 / ticks.length}% 100%`}
                        aria-hidden="true"
                    ></span>
                {/if}
            </button>
            {#each placedWarnings as { warning, startIndex, endIndex } (`${warning.rule}-${warning.seq_number}`)}
                {#if warning.rule === 'gap'}
                    <button
                        type="button"
                        class="absolute inset-y-0 cursor-pointer border-y border-destructive bg-destructive/30 hover:bg-destructive/50"
                        style:left={`${(startIndex / ticks.length) * 100}%`}
                        style:width={`${((endIndex - startIndex + 1) / ticks.length) * 100}%`}
                        aria-label={warningTitle(warning)}
                        title={warningTitle(warning)}
                        onclick={() => onSelectWarning?.(warning)}
                    ></button>
                {:else}
                    <button
                        type="button"
                        class="absolute -bottom-2 z-10 -translate-x-1/2 text-[10px] leading-none text-destructive hover:text-destructive/70"
                        style:left={`${((startIndex + 0.5) / ticks.length) * 100}%`}
                        aria-label={warningTitle(warning)}
                        title={warningTitle(warning)}
                        onclick={() => onSelectWarning?.(warning)}
                    >
                        ▲
                    </button>
                {/if}
            {/each}
            {#if extent}
                <TrackExtendHandles
                    {extent}
                    tickCount={ticks.length}
                    {drag}
                    label={`${track.annotation_label_name} track ${track.object_track_number}`}
                    enabled={Boolean(onExtend)}
                />
            {/if}
        </div>
    </TimelineLane>
</div>
