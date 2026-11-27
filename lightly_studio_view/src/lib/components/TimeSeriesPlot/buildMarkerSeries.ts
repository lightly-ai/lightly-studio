import type { ScatterSeriesOption } from 'echarts';
import type { ChartGroup } from './getChartGroups';
import type { TimeSeriesMarker, TimeSeriesSignal } from './types';

// Canvas colors cannot read CSS variables. The error color matches --destructive of the light
// theme. The warning color is Tailwind amber-500.
const SEVERITY_COLORS = { warning: '#f59e0b', error: 'hsl(0, 72%, 51%)' } as const;
// Tailwind gray-200: brighter than the grid lines, distinct from the severity colors.
const CURSOR_COLOR = '#e5e7eb';
const MARKER_SYMBOL_SIZE = 8;
const RANGE_OPACITY = 0.15;

/** Prefix of the scatter series that holds the markers and the cursor of a chart. */
export const MARKER_SERIES_PREFIX = 'markers:';

type RangeMarker = TimeSeriesMarker & { xEnd: number };
type MarkAreaStart = {
    xAxis: number;
    name: string;
    markerId: string;
    itemStyle: { color: string; opacity: number };
};

interface BuildMarkerSeriesParams {
    chart: ChartGroup;
    chartIndex: number;
    signals: readonly TimeSeriesSignal[];
    markers: readonly TimeSeriesMarker[];
    cursorX?: number;
}

/** Builds the series with the markers and the cursor of one chart. */
export function buildMarkerSeries({
    chart,
    chartIndex,
    signals,
    markers,
    cursorX
}: BuildMarkerSeriesParams): ScatterSeriesOption {
    const pointMarkers = markers.filter((marker) => marker.xEnd === undefined);
    const rangeMarkers = markers.filter(isRangeMarker);
    const pointItems = pointMarkers.flatMap((marker) => toPointItems(marker, chart, signals));
    const lineMarkers = pointMarkers.filter((marker) => isVerticalLine(marker, chart, signals));
    const cursorLines = cursorX === undefined ? [] : [toCursorLine(cursorX)];

    return {
        type: 'scatter',
        id: `${MARKER_SERIES_PREFIX}${chart.id}`,
        name: `${MARKER_SERIES_PREFIX}${chart.id}`,
        xAxisIndex: chartIndex,
        yAxisIndex: chartIndex,
        symbolSize: MARKER_SYMBOL_SIZE,
        z: 3,
        data: pointItems,
        markLine: {
            symbol: 'none',
            label: { show: false },
            data: [...cursorLines, ...lineMarkers.map(toMarkerLine)]
        },
        markArea: { label: { show: false }, data: rangeMarkers.map(toRangeBand) }
    };
}

function isRangeMarker(marker: TimeSeriesMarker): marker is RangeMarker {
    return marker.xEnd !== undefined;
}

function severityColor(marker: TimeSeriesMarker): string {
    return SEVERITY_COLORS[marker.severity ?? 'warning'];
}

function findSignalY(signals: readonly TimeSeriesSignal[], signalId: string, x: number) {
    const signal = signals.find((candidate) => candidate.id === signalId);
    return signal?.points.find((point) => point.x === x)?.y ?? null;
}

/** A marker without a value on its signal line has no point, so it becomes a vertical line. */
function isVerticalLine(
    marker: TimeSeriesMarker,
    chart: ChartGroup,
    signals: readonly TimeSeriesSignal[]
): boolean {
    if (marker.signalId === undefined) return true;
    const isOnChart = chart.signalIds.includes(marker.signalId);
    return isOnChart && findSignalY(signals, marker.signalId, marker.x) === null;
}

function toPointItems(
    marker: TimeSeriesMarker,
    chart: ChartGroup,
    signals: readonly TimeSeriesSignal[]
) {
    if (marker.signalId === undefined || !chart.signalIds.includes(marker.signalId)) return [];
    const y = findSignalY(signals, marker.signalId, marker.x);
    if (y === null) return [];
    return [
        {
            value: [marker.x, y],
            name: marker.label,
            markerId: marker.id,
            itemStyle: { color: severityColor(marker) }
        }
    ];
}

function toMarkerLine(marker: TimeSeriesMarker) {
    return {
        xAxis: marker.x,
        name: marker.label,
        markerId: marker.id,
        lineStyle: { color: severityColor(marker), type: 'solid' as const }
    };
}

function toCursorLine(cursorX: number) {
    return { xAxis: cursorX, lineStyle: { color: CURSOR_COLOR, type: 'solid' as const } };
}

function toRangeBand(marker: RangeMarker): [MarkAreaStart, { xAxis: number }] {
    return [
        {
            xAxis: marker.x,
            name: marker.label,
            markerId: marker.id,
            itemStyle: { color: severityColor(marker), opacity: RANGE_OPACITY }
        },
        { xAxis: marker.xEnd }
    ];
}
