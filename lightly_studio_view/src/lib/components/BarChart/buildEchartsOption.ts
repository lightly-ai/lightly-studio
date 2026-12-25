import type { EChartsCoreOption } from 'echarts/core';
import { truncate } from 'lodash-es';
import {
    CHART_AXIS_LABEL,
    CHART_LINE_COLOR,
    CHART_TEXT_COLOR,
    formatFloat
} from '#lib/utils/index.ts';
import type { CategoryCount, CategoryCountSeries } from './types';
import { assignSeriesColors } from './seriesColors';
import { buildGroupedSeries, categoryKey } from './buildGroupedSeries';
import { buildStandardSeries } from './buildStandardSeries';
import { buildChartTooltipFormatter } from './buildChartTooltipFormatter';

export { colorForSeries } from './seriesColors';

/** Bar layout: 'vertical' bars grow upward, 'horizontal' bars grow rightward. */
export type BarChartOrientation = 'vertical' | 'horizontal';
export type BarChartValueMode = 'number' | 'percentage';

interface BuildEchartsOptionOptions {
    /**
     * Denominator for tooltip percentages. Pass the sum over all categories
     * when `data` is a subset (e.g. top-N), so percentages stay relative to
     * the full dataset. Defaults to the sum of `data`.
     */
    totalCount?: number;
    /** Bar orientation (default 'vertical'). */
    orientation?: BarChartOrientation;
    /** Top chart-grid padding in px (default 16). */
    gridTopPx?: number;
    /** Named grouped-bar series rendered instead of the single `data` series. */
    series?: CategoryCountSeries[];
    /** Whether bars show raw counts or each series' percentage distribution. */
    valueMode?: BarChartValueMode;
}
/** Top padding reserved for the grouped-bar legend, in px. */
export const GROUPED_GRID_TOP_PX = 48;

/** Builds the ECharts option for a category-count bar chart (pass to `setOption`). */
export function buildEchartsOption(
    data: CategoryCount[],
    options: BuildEchartsOptionOptions = {}
): EChartsCoreOption {
    const totalCount = options.totalCount ?? data.reduce((sum, item) => sum + item.count, 0);
    const isHorizontal = options.orientation === 'horizontal';
    const groupedSeries = options.series ?? [];
    const isGrouped = groupedSeries.length > 0;
    const valueMode = options.valueMode ?? 'number';
    const gridTopPx = isGrouped ? GROUPED_GRID_TOP_PX : (options.gridTopPx ?? 16);

    // Render a grey background bar at the full count when sidebar filters reduce
    // some bars below their unfiltered height. This keeps the original distribution
    // visible as context while the foreground bar communicates the filtered portion.
    const hasActiveFilter = data.some(
        (item) => item.filteredCount !== undefined && item.filteredCount !== item.count
    );

    const toChartValue = (count: number, denominator: number): number =>
        valueMode === 'percentage' && denominator > 0 ? (count / denominator) * 100 : count;

    const chartSeries = isGrouped
        ? buildGroupedSeries(
              data,
              groupedSeries,
              assignSeriesColors(groupedSeries.map((series) => series.id)),
              toChartValue
          )
        : buildStandardSeries(data, hasActiveFilter, (count) => toChartValue(count, totalCount));

    return {
        backgroundColor: 'transparent',
        tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'shadow' },
            appendTo: 'body',
            formatter: buildChartTooltipFormatter({
                isGrouped,
                data,
                groupedSeries,
                totalCount,
                hasActiveFilter
            })
        },
        legend: isGrouped
            ? { type: 'scroll', top: 0, textStyle: { color: CHART_TEXT_COLOR } }
            : undefined,
        grid: { left: 8, right: 8, top: gridTopPx, bottom: 8, containLabel: true },
        ...buildAxes(data, isHorizontal, valueMode),
        series: chartSeries
    };
}

function buildAxes(data: CategoryCount[], isHorizontal: boolean, valueMode: BarChartValueMode) {
    const categoryAxis = buildCategoryAxis(data, isHorizontal);
    const valueAxis = buildValueAxis(valueMode);
    // Swap which axis holds the categories so bars grow rightward when horizontal.
    return isHorizontal
        ? { xAxis: valueAxis, yAxis: categoryAxis }
        : { xAxis: categoryAxis, yAxis: valueAxis };
}

function buildCategoryAxis(data: CategoryCount[], isHorizontal: boolean) {
    const categoryLabels = new Map(data.map((item) => [categoryKey(item), item.label]));
    return {
        type: 'category' as const,
        data: data.map(categoryKey),
        axisLabel: {
            // Vertical layout rotates long labels so they don't overflow the
            // canvas edge (echarts containLabel ignores rotation); horizontal
            // layout has room for flat labels down the left gutter.
            rotate: isHorizontal ? 0 : 60,
            interval: 0,
            color: CHART_TEXT_COLOR,
            fontSize: 12,
            // Cap long labels on the axis; the tooltip still shows the full name.
            formatter: (key: string) =>
                truncate(categoryLabels.get(key) ?? key, { length: 24, omission: '…' })
        },
        axisLine: { lineStyle: { color: CHART_LINE_COLOR } },
        axisTick: { alignWithLabel: true },
        // Keep the highest bar at the top when horizontal (data is pre-sorted).
        inverse: isHorizontal
    };
}

function buildValueAxis(valueMode: BarChartValueMode) {
    const isPercentage = valueMode === 'percentage';
    return {
        type: 'value' as const,
        // Counts are whole numbers, so keep ticks on integer boundaries. Without
        // this, a max count of 1 makes ECharts split [0,1] into 0.2 steps and
        // render fractional labels (0, 0.2, 0.4 …).
        minInterval: isPercentage ? undefined : 1,
        // Percentage mode is *not* pinned to 100%: ECharts scales the axis to the
        // tallest bar (rounded up to a nice tick), so a distribution whose biggest
        // share is 12% fills the plot instead of hugging the baseline.
        axisLabel: isPercentage
            ? { ...CHART_AXIS_LABEL, formatter: (value: number) => `${formatFloat(value)}%` }
            : CHART_AXIS_LABEL,
        splitLine: { lineStyle: { color: CHART_LINE_COLOR } }
    };
}
