import type { EChartsOption, LineSeriesOption } from 'echarts';
import { assignSeriesColors } from '$lib/components/BarChart';
import { CHART_AXIS_LABEL, CHART_LINE_COLOR, CHART_TEXT_COLOR, formatFloat } from '$lib/utils';
import { buildMarkerSeries } from './buildMarkerSeries';
import { buildTooltipFormatter } from './buildTooltipFormatter';
import { formatChartTitle, getChartGroups, type ChartGroup } from './getChartGroups';
import type { TimeSeriesGroup, TimeSeriesMarker, TimeSeriesSignal } from './types';

export { getChartGroups } from './getChartGroups';

// Every chart takes one slot: a header with the title and the legend, then the grid.
const HEADER_HEIGHT_PX = 28;
const GRID_HEIGHT_PX = 100;
const X_LABELS_HEIGHT_PX = 28;
const GRID_LEFT_PX = 56;
const GRID_RIGHT_PX = 16;
const Y_LABEL_MAX_DIGITS = 2;
const TITLE_FONT_SIZE = 12;
const LINE_WIDTH = 1.5;

interface BuildTimeSeriesOptionParams {
    signals: readonly TimeSeriesSignal[];
    groups?: readonly TimeSeriesGroup[];
    markers?: readonly TimeSeriesMarker[];
    cursorX?: number;
    formatX?: (x: number) => string;
    /** Smallest step between x axis ticks, e.g. 1 for frame numbers. */
    xMinInterval?: number;
}

/** Returns the canvas height for the given number of charts. */
export function getPlotHeightPx(chartCount: number): number {
    return chartCount * (HEADER_HEIGHT_PX + GRID_HEIGHT_PX) + X_LABELS_HEIGHT_PX;
}

/** Builds the ECharts option with one stacked chart per group, all on one shared x axis. */
export function buildTimeSeriesOption({
    signals,
    groups = [],
    markers = [],
    cursorX,
    formatX = (x) => formatFloat(x),
    xMinInterval
}: BuildTimeSeriesOptionParams): EChartsOption {
    const charts = getChartGroups(signals, groups);
    const colors = assignSeriesColors(signals.map((signal) => signal.id));
    const xExtent = getXExtent({ signals, markers, cursorX });
    const chartIndices = charts.map((_, index) => index);
    const signalsOfChart = (chart: ChartGroup) =>
        signals.filter((signal) => chart.signalIds.includes(signal.id));

    return {
        backgroundColor: 'transparent',
        animation: false,
        title: charts.map((chart, index) => ({
            text: formatChartTitle(chart),
            left: GRID_LEFT_PX,
            top: getSlotTopPx(index),
            textStyle: { color: CHART_TEXT_COLOR, fontSize: TITLE_FONT_SIZE }
        })),
        legend: charts.flatMap((chart, index) => buildLegend(chart, index, signals)),
        grid: chartIndices.map((index) => ({
            left: GRID_LEFT_PX,
            right: GRID_RIGHT_PX,
            // ECharts 6 moves a grid edge to fit its axis labels; the charts must line up instead.
            outerBoundsMode: 'none' as const,
            top: getSlotTopPx(index) + HEADER_HEIGHT_PX,
            height: GRID_HEIGHT_PX
        })),
        xAxis: chartIndices.map((index) => ({
            type: 'value',
            gridIndex: index,
            ...xExtent,
            minInterval: xMinInterval,
            axisLabel: {
                ...CHART_AXIS_LABEL,
                show: index === charts.length - 1,
                formatter: (x: number) => formatX(x)
            },
            axisLine: { lineStyle: { color: CHART_LINE_COLOR } },
            splitLine: { show: false }
        })),
        yAxis: charts.map((chart, index) => ({
            type: 'value',
            gridIndex: index,
            max: buildYAxisMax(signalsOfChart(chart)),
            axisLabel: {
                ...CHART_AXIS_LABEL,
                formatter: (value: number) => formatFloat(value, Y_LABEL_MAX_DIGITS)
            },
            splitLine: { lineStyle: { color: CHART_LINE_COLOR } }
        })),
        axisPointer: { link: [{ xAxisIndex: 'all' }] },
        dataZoom: [{ type: 'inside', xAxisIndex: chartIndices, filterMode: 'none' }],
        tooltip: {
            trigger: 'axis',
            appendTo: 'body',
            formatter: buildTooltipFormatter({ signals, formatX })
        },
        series: charts.flatMap((chart, chartIndex) => [
            ...signalsOfChart(chart).map((signal) =>
                buildLineSeries(signal, chartIndex, colors.get(signal.id))
            ),
            buildMarkerSeries({ chart, chartIndex, signals, markers, cursorX })
        ])
    };
}

function getSlotTopPx(chartIndex: number): number {
    return chartIndex * (HEADER_HEIGHT_PX + GRID_HEIGHT_PX);
}

/** Keeps the markers and the cursor in view when they are outside the points of the signals. */
function getXExtent({
    signals,
    markers,
    cursorX
}: Pick<BuildTimeSeriesOptionParams, 'signals' | 'cursorX'> & {
    markers: readonly TimeSeriesMarker[];
}): { min?: number; max?: number } {
    const pointXs = signals.flatMap((signal) => signal.points.map((point) => point.x));
    const signalIds = new Set(signals.map((signal) => signal.id));
    const markerXs = markers.flatMap((marker) => {
        if (marker.xEnd !== undefined) return [marker.x, marker.xEnd];
        const isIgnored = marker.signalId !== undefined && !signalIds.has(marker.signalId);
        return isIgnored ? [] : [marker.x];
    });
    const cursorXs = cursorX === undefined ? [] : [cursorX];
    const xs = [...pointXs, ...markerXs, ...cursorXs];
    if (xs.length === 0) return {};
    return { min: Math.min(...xs), max: Math.max(...xs) };
}

function buildLegend(chart: ChartGroup, chartIndex: number, signals: readonly TimeSeriesSignal[]) {
    const hasSeveralSignals = chart.signalIds.length > 1;
    if (!hasSeveralSignals) return [];
    const labels = signals
        .filter((signal) => chart.signalIds.includes(signal.id))
        .map((signal) => signal.label);
    return [
        {
            data: labels,
            top: getSlotTopPx(chartIndex),
            right: GRID_RIGHT_PX,
            textStyle: { color: CHART_TEXT_COLOR }
        }
    ];
}

/** Keeps the thresholds in view when all values are below them. */
function buildYAxisMax(signals: readonly TimeSeriesSignal[]) {
    const thresholds = signals.flatMap((signal) =>
        signal.threshold === undefined ? [] : [signal.threshold]
    );
    if (thresholds.length === 0) return undefined;
    const maxThreshold = Math.max(...thresholds);
    return (extent: { max: number }) => Math.max(extent.max, maxThreshold);
}

function buildLineSeries(
    signal: TimeSeriesSignal,
    chartIndex: number,
    color?: string
): LineSeriesOption {
    return {
        type: 'line' as const,
        id: signal.id,
        name: signal.label,
        xAxisIndex: chartIndex,
        yAxisIndex: chartIndex,
        data: signal.points.map((point) => [point.x, point.y]),
        connectNulls: false,
        showSymbol: false,
        color,
        lineStyle: { width: LINE_WIDTH },
        markLine:
            signal.threshold === undefined
                ? undefined
                : {
                      symbol: 'none',
                      silent: true,
                      label: { show: false },
                      lineStyle: { type: 'dashed' as const, color },
                      data: [{ yAxis: signal.threshold }]
                  }
    };
}
