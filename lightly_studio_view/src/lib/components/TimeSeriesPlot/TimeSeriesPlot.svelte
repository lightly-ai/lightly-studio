<script lang="ts">
    import { cn } from '$lib/utils';
    import {
        buildTimeSeriesOption,
        getChartGroups,
        getPlotHeightPx
    } from './buildTimeSeriesOption';
    import { createTimeSeriesChart, setTimeSeriesOption } from './createTimeSeriesChart';
    import { findNearestX } from './findNearestX';
    import type { TimeSeriesGroup, TimeSeriesMarker, TimeSeriesSignal } from './types';

    interface Props {
        title: string;
        signals: TimeSeriesSignal[];
        groups?: TimeSeriesGroup[];
        markers?: TimeSeriesMarker[];
        /** Drawn as a vertical line on every chart. */
        cursorX?: number;
        /** Formats the x axis labels and the tooltip header. */
        formatX?: (x: number) => string;
        /** Smallest step between x axis ticks, e.g. 1 for frame numbers. */
        xMinInterval?: number;
        onMarkerClick?: (marker: TimeSeriesMarker) => void;
        /** Called with the nearest x of the data on a click in a chart. */
        onXClick?: (x: number) => void;
        class?: string;
    }

    const {
        title,
        signals,
        groups = [],
        markers = [],
        cursorX,
        formatX,
        xMinInterval,
        onMarkerClick,
        onXClick,
        class: className
    }: Props = $props();

    let container: HTMLDivElement | undefined = $state();
    let chart: ReturnType<typeof createTimeSeriesChart>['chart'] | null = $state(null);

    const chartCount = $derived(getChartGroups(signals, groups).length);
    const heightPx = $derived(getPlotHeightPx(chartCount));

    $effect(() => {
        if (!container) return;
        const setup = createTimeSeriesChart({
            container,
            getChartCount: () => chartCount,
            onMarkerClick: (markerId) => {
                const marker = markers.find((candidate) => candidate.id === markerId);
                if (marker) onMarkerClick?.(marker);
            },
            onXClick: (x) => onXClick?.(findNearestX(signals, x))
        });
        chart = setup.chart;
        return () => {
            setup.destroy();
            chart = null;
        };
    });

    $effect(() => {
        if (!chart) return;
        setTimeSeriesOption(
            chart,
            buildTimeSeriesOption({ signals, groups, markers, cursorX, formatX, xMinInterval })
        );
    });
</script>

<div class={cn('flex flex-col gap-2', className)}>
    <h3 class="text-sm font-medium">{title}</h3>
    {#if signals.length === 0}
        <div class="p-4 text-center text-sm text-muted-foreground">No data</div>
    {:else}
        <div bind:this={container} class="w-full" style="height: {heightPx}px"></div>
    {/if}
</div>
