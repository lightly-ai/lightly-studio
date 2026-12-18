import type { EChartsCoreOption } from 'echarts/core';
import {
    CHART_AXIS_LABEL,
    CHART_LINE_COLOR,
    formatFloat,
    formatInteger,
    formatPercent
} from '#lib/utils/index.ts';
import escape from 'lodash-es/escape';
import { assignSeriesColors, GROUPED_GRID_TOP_PX } from '#lib/components/BarChart/index.ts';
import type { HistogramData, HistogramRange, HistogramSeries } from './types';

// Same accent as BarChart (the Lightly primary green, --color-lightly-primary).
const BAR_COLOR = '#3bd99f';
// Bins outside the selected range: dimmed but still legible against the panel.
const BAR_COLOR_DIMMED = '#4b5563';

// Gap between adjacent bins, in px. Carved out of each bin's right edge, so it
// is exactly this wide everywhere (the edges are snapped to integer pixels).
const BIN_GAP_PX = 1;

export interface HistogramOptionOptions {
    /**
     * Renders numeric axes: bin-edge values along the x-axis and counts along
     * the y-axis. Off by default for the inline filter-panel variant, where
     * the range slider underneath provides the x-scale and axis gutters would
     * break the bar ↔ slider alignment.
     */
    showAxes?: boolean;
    /**
     * Named histograms rendered side-by-side on the same bin axis, *instead of*
     * `data`'s own bars - the same substitution `BarChart` makes for grouped
     * category series, so a metadata panel comparing tags reads the same whether
     * the key is numeric or categorical. `data` still defines the shared bin
     * edges, the x-axis domain and the tooltip's interval labels.
     */
    series?: HistogramSeries[];
    /**
     * Whether bin heights show raw counts or their share of a total. Without
     * comparison series that total is the histogram's own; with them, each series
     * is normalized by *its own* total, so tags holding very different numbers of
     * samples stay comparable by shape (the same rule `BarChart` applies to
     * grouped category series).
     */
    valueMode?: 'number' | 'percentage';
}

/** A single bar: the half-open value interval `[start, end)` and its count. */
interface HistogramBin {
    start: number;
    end: number;
    count: number;
}

/** Inputs the x-axis needs to map integer bin indices back to domain values. */
interface HistogramAxisOptions {
    /** Number of bins; also the x-axis max (indices run `0..binCount`). */
    binCount: number;
    /** Left edge of the first bin (domain minimum). */
    domainMin: number;
    /** Right edge of the last bin (domain maximum). */
    domainMax: number;
    /** Whether axis chrome is rendered (see `HistogramOptionOptions.showAxes`). */
    showAxes: boolean;
}

/** Inputs the bar series needs: the bins and the optional highlight range. */
interface HistogramSeriesOptions {
    bins: HistogramBin[];
    /** Selected value range; bins outside it render dimmed. Omit to highlight all. */
    range?: HistogramRange;
    comparisonSeries?: HistogramSeries[];
    valueMode: NonNullable<HistogramOptionOptions['valueMode']>;
}

/**
 * A bin is highlighted when its interior overlaps the selected range. Bin `i`
 * covers the half-open interval `[edges[i], edges[i + 1])`, so a range that
 * merely touches a bin's edge does not select it — selecting exactly one bin
 * highlights exactly one bar, not its neighbors.
 */
export function isBinInRange(binStart: number, binEnd: number, range: HistogramRange): boolean {
    // Zero-width bin (constant-valued field): compare inclusively.
    if (binStart === binEnd) {
        return binStart >= range.min && binStart <= range.max;
    }
    return binEnd > range.min && binStart < range.max;
}

// Minimal typings for the ECharts custom-series render callback (the full types
// live in echarts' internal type surface, not in echarts/core). ECharts calls
// `renderItem(params, api)`; we ignore `params` and read everything — including
// the bin center, which we encode as dimension 0 — through `api`.
interface RenderItemApi {
    /** Reads encoded dimension `d` of the current item (0 = bin center, 1 = count). */
    value: (dimension: number) => number;
    /** Maps a data-space point `[index, value]` to pixel coordinates `[x, y]`. */
    coord: (point: [number, number]) => [number, number];
    /** Maps a data-space span `[dx, dy]` to its pixel size `[width, height]`. */
    size: (span: [number, number]) => [number, number];
    /** Resolved visual for the current item; `'color'` returns its itemStyle fill. */
    visual: (visualType: string) => string;
}

/**
 * Draws one bin as a pixel-snapped rect with a uniform 1px gap to its right
 * neighbor. The built-in bar series computes fractional per-bar widths, and
 * canvas antialiasing turns those fractional boundaries into uneven hairline
 * seams. Rounding both edges of every bin to integers makes the bar widths and
 * the gaps between them consistent regardless of chart width.
 *
 * The x-axis is a value axis over bin indices. `api.value(0)` is the bin
 * *center* `i + 0.5` (see `buildSeries`), so we step back half a band to the
 * left edge `i`; bin `i` spans `[i, i + 1]` and `api.coord` maps it to pixels.
 */
export function renderHistogramBin(_params: unknown, api: RenderItemApi): Record<string, unknown> {
    return renderHistogramBinForSeries(api, 0, 1);
}

function renderHistogramBinForSeries(
    api: RenderItemApi,
    seriesIndex: number,
    seriesCount: number
): Record<string, unknown> {
    const index = api.value(0) - 0.5;
    const count = api.value(1);
    const [leftX, topY] = api.coord([index, count]);
    const [, baseY] = api.coord([index, 0]);
    const [bandWidth] = api.size([1, 0]);

    const left = Math.round(leftX + (bandWidth * seriesIndex) / seriesCount);
    const right = Math.round(leftX + (bandWidth * (seriesIndex + 1)) / seriesCount) - BIN_GAP_PX;
    const top = Math.round(topY);

    return {
        type: 'rect',
        shape: {
            x: left,
            y: top,
            // Never collapse below 1px, however narrow the bins get.
            width: Math.max(1, right - left),
            height: Math.round(baseY) - top
        },
        style: { fill: api.visual('color') }
    };
}

/**
 * Builds the ECharts option for a histogram (pass to `setOption`). By default
 * there is no axes chrome — the inline variant sits directly above a range
 * slider that provides the x-scale — and bars span the full width edge to
 * edge. Pass `showAxes: true` (distribution panel) to render bin-edge values
 * on the x-axis and counts on the y-axis.
 */
export function buildHistogramOption(
    data: HistogramData,
    range?: HistogramRange,
    options: HistogramOptionOptions = {}
): EChartsCoreOption {
    const bins = buildBins(data);
    const showAxes = options.showAxes ?? false;
    const comparisonSeries = options.series ?? [];
    const isGrouped = comparisonSeries.length > 0;
    const valueMode = options.valueMode ?? 'number';
    const axisOptions = {
        binCount: data.counts.length,
        domainMin: data.binEdges[0],
        domainMax: data.binEdges[data.binEdges.length - 1],
        showAxes
    };

    return {
        backgroundColor: 'transparent',
        tooltip: buildTooltip(bins, comparisonSeries),
        legend:
            isGrouped && showAxes
                ? { type: 'scroll', top: 0, textStyle: { color: CHART_AXIS_LABEL.color } }
                : undefined,
        grid: buildGrid(showAxes, isGrouped),
        xAxis: buildXAxis(axisOptions),
        yAxis: buildYAxis(showAxes, valueMode),
        series: buildSeries({ bins, range, comparisonSeries, valueMode })
    };
}

/** Pairs each count with its bin's edges (`counts[i]` spans `binEdges[i..i+1]`). */
function buildBins(data: HistogramData): HistogramBin[] {
    return data.counts.map((count, index) => ({
        start: data.binEdges[index],
        end: data.binEdges[index + 1],
        count
    }));
}

/** Tooltip showing the hovered bin's interval, count, and share of the total. */
function buildTooltip(
    bins: HistogramBin[],
    comparisonSeries: HistogramSeries[]
): Record<string, unknown> {
    const totalCount = bins.reduce((sum, bin) => sum + bin.count, 0);
    return {
        trigger: 'axis',
        axisPointer: { type: 'line' },
        // Let the tooltip escape the short inline canvas instead of being clipped.
        confine: false,
        formatter: (params: { dataIndex: number; marker?: string; seriesIndex?: number }[]) => {
            const dataIndex = params[0]?.dataIndex;
            const bin = bins[dataIndex];
            if (!bin) return '';
            if (comparisonSeries.length > 0) {
                // echarts drops series that have no value at the hovered bin, so
                // `params` is not positionally aligned with `comparisonSeries`.
                const markers = new Map(
                    params.map((param) => [param.seriesIndex, param.marker ?? ''])
                );
                const values = comparisonSeries
                    .map((series, index) => {
                        const count = series.data.counts[dataIndex] ?? 0;
                        const total = seriesTotal(series);
                        const percent = total > 0 ? ` (${formatPercent(count / total)})` : '';
                        return `${markers.get(index) ?? ''}${escape(series.label)}: <b>${formatInteger(count)}</b>${percent}`;
                    })
                    .join('<br/>');
                return `<b>${formatFloat(bin.start)} – ${formatFloat(bin.end)}</b><br/>${values}`;
            }
            const percent = totalCount > 0 ? ` (${formatPercent(bin.count / totalCount)})` : '';
            return (
                `<b>${formatFloat(bin.start)} – ${formatFloat(bin.end)}</b><br/>` +
                `Count: <b>${formatInteger(bin.count)}</b>${percent}`
            );
        }
    };
}

/** Plot padding: gutters for labels when axes show, flush to the edges when not. */
function buildGrid(showAxes: boolean, isGrouped: boolean): Record<string, unknown> {
    // containLabel reserves gutters for labels; right padding avoids clipping.
    return showAxes
        ? {
              left: 4,
              right: 16,
              top: isGrouped ? GROUPED_GRID_TOP_PX : 8,
              bottom: 4,
              containLabel: true
          }
        : { left: 0, right: 0, top: 2, bottom: 0 };
}

/**
 * Value x-axis spanning `0..binCount`. Tick labels convert the integer bin
 * index back to a domain value, so edges read as real numbers, not indices.
 */
function buildXAxis(options: HistogramAxisOptions): Record<string, unknown> {
    const indexToValue = (index: number): number =>
        options.domainMin + (index / options.binCount) * (options.domainMax - options.domainMin);
    return {
        type: 'value',
        min: 0,
        max: options.binCount,
        show: options.showAxes,
        axisLabel: {
            ...CHART_AXIS_LABEL,
            formatter: (index: number) => formatFloat(indexToValue(index))
        },
        axisLine: { lineStyle: { color: CHART_LINE_COLOR } },
        axisTick: { lineStyle: { color: CHART_LINE_COLOR } },
        splitLine: { show: false }
    };
}

/** Value y-axis for counts, with whole-number ticks. */
function buildYAxis(
    showAxes: boolean,
    valueMode: NonNullable<HistogramOptionOptions['valueMode']>
): Record<string, unknown> {
    return {
        type: 'value',
        show: showAxes,
        // Counts are whole numbers; avoid fractional tick labels.
        minInterval: valueMode === 'number' ? 1 : undefined,
        // Percentage mode is *not* pinned to 100%: ECharts scales the axis to the
        // tallest bin (rounded up to a nice tick), so a flat distribution whose
        // biggest bin is 12% fills the plot instead of hugging the baseline.
        axisLabel:
            valueMode === 'percentage'
                ? { ...CHART_AXIS_LABEL, formatter: (value: number) => `${formatFloat(value)}%` }
                : CHART_AXIS_LABEL,
        splitLine: { lineStyle: { color: CHART_LINE_COLOR } }
    };
}

/**
 * Total count of a comparison series - the denominator for its percentage bars.
 * Shared by the bar heights and the tooltip so the two cannot drift apart.
 */
function seriesTotal(series: HistogramSeries): number {
    return series.data.counts.reduce((sum, count) => sum + count, 0);
}

/**
 * The custom bar series: one pixel-snapped rect per bin (see
 * `renderHistogramBin`), each colored by whether it falls in the range.
 */
function buildSeries(options: HistogramSeriesOptions): Record<string, unknown>[] {
    const comparisonSeries = options.comparisonSeries ?? [];
    const binsTotal = options.bins.reduce((sum, bin) => sum + bin.count, 0);
    const toChartValue = (count: number, total: number): number =>
        options.valueMode === 'percentage' && total > 0 ? (count / total) * 100 : count;
    if (comparisonSeries.length > 0) {
        const colors = assignSeriesColors(comparisonSeries.map(({ id }) => id));
        return comparisonSeries.map((series, seriesIndex) => {
            const seriesColor = colors.get(series.id);
            const total = seriesTotal(series);
            return {
                type: 'custom',
                name: series.label,
                // The legend swatch and the axis-tooltip markers are drawn from the
                // series colour, not from the per-bin `itemStyle` below. Without both
                // of these echarts falls back to its own palette and the labels stop
                // matching the bars.
                color: seriesColor,
                itemStyle: { color: seriesColor },
                renderItem: (_params: unknown, api: RenderItemApi) =>
                    renderHistogramBinForSeries(api, seriesIndex, comparisonSeries.length),
                encode: { x: 0, y: 1 },
                data: series.data.counts.map((count, index) => {
                    const bin = options.bins[index];
                    const dimmed =
                        options.range && bin && !isBinInRange(bin.start, bin.end, options.range);
                    return {
                        value: [index + 0.5, toChartValue(count, total)],
                        itemStyle: { color: dimmed ? BAR_COLOR_DIMMED : seriesColor }
                    };
                })
            };
        });
    }
    return [
        {
            type: 'custom',
            renderItem: renderHistogramBin,
            encode: { x: 0, y: 1 },
            data: options.bins.map((bin, index) => ({
                // x is the bin *center* (index + 0.5), not the left edge, so the
                // axis-trigger tooltip snaps the pointer to the bar the cursor is
                // actually over. A left-edge point would snap to the next bin once
                // the cursor passed a bar's midpoint. `renderHistogramBin` steps
                // back half a band to recover the left edge for drawing.
                value: [index + 0.5, toChartValue(bin.count, binsTotal)],
                itemStyle: {
                    color:
                        !options.range || isBinInRange(bin.start, bin.end, options.range)
                            ? BAR_COLOR
                            : BAR_COLOR_DIMMED
                }
            }))
        }
    ];
}
