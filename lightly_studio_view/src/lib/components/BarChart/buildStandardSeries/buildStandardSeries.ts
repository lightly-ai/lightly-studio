import { CHART_EMPHASIS } from '#lib/utils/index.ts';
import type { CategoryCount } from '../types';

// Same accent as Histogram (the Lightly primary green, --color-lightly-primary #3bd99f).
const BAR_COLOR = 'rgba(59,217,159,0.85)';
// Bars not in the active selection render dimmed, matching the histogram behaviour.
const BAR_COLOR_DIMMED = '#4b5563';
// Full-dataset context bars drawn behind the filtered foreground bars.
// Matches CHART_LINE_COLOR so background bars blend with the chart grid lines.
const BAR_COLOR_BACKGROUND = '#374151';

/** Builds the ECharts series array for a single-series bar chart. */
export function buildStandardSeries(
    data: CategoryCount[],
    hasActiveFilter: boolean,
    toChartValue: (count: number) => number
) {
    // When any category is actively selected, dim the rest — mirrors the range
    // highlighting in the numeric Histogram where out-of-range bins go grey.
    const hasAnySelected = data.some((item) => item.selected === true);

    // Foreground bar: coloured at the filtered count (or full count when no filter).
    const foregroundSeries = {
        type: 'bar',
        data: data.map((item) =>
            buildForegroundBar(item, { hasActiveFilter, hasAnySelected, toChartValue })
        ),
        itemStyle: { color: BAR_COLOR },
        barCategoryGap: '25%',
        // Overlay on top of the background series (barGap: '-100%' makes the bar
        // occupy the same slot as the preceding series instead of shifting right).
        ...(hasActiveFilter ? { barGap: '-100%' } : {}),
        emphasis: CHART_EMPHASIS
    };
    if (!hasActiveFilter) return [foregroundSeries];

    // Background series: full (unfiltered) count, always grey — only rendered
    // when the filter is active and at least one bar is visibly reduced.
    const backgroundSeries = {
        type: 'bar',
        data: data.map((item) => ({
            value: toChartValue(item.count),
            itemStyle: { color: BAR_COLOR_BACKGROUND, opacity: barOpacity(item) }
        })),
        barCategoryGap: '25%',
        // Suppress hover highlight on the background so emphasis styling
        // (colour change, scale) only fires on the foreground bars.
        emphasis: { disabled: true }
    };
    return [backgroundSeries, foregroundSeries];
}

interface ForegroundBarContext {
    hasActiveFilter: boolean;
    hasAnySelected: boolean;
    toChartValue: (count: number) => number;
}

function buildForegroundBar(
    item: CategoryCount,
    { hasActiveFilter, hasAnySelected, toChartValue }: ForegroundBarContext
) {
    // Simple items with no selection/filter state can be returned as raw numbers,
    // which ECharts renders without per-item itemStyle overhead.
    if (item.selected == null && item.selectable == null && item.filteredCount == null) {
        return toChartValue(item.count);
    }
    const foregroundCount = hasActiveFilter ? (item.filteredCount ?? item.count) : item.count;
    const isDimmed = hasAnySelected && !item.selected;
    return {
        value: toChartValue(foregroundCount),
        itemStyle: { color: isDimmed ? BAR_COLOR_DIMMED : BAR_COLOR, opacity: barOpacity(item) }
    };
}

function barOpacity(item: CategoryCount): number {
    return item.selectable === false ? 0.45 : 1;
}
