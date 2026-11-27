import type { TooltipComponentFormatterCallbackParams } from 'echarts';
import { escape } from 'lodash-es';
import { formatFloat } from '$lib/utils';
import { MARKER_SERIES_PREFIX } from './buildMarkerSeries';
import type { TimeSeriesSignal } from './types';

type TooltipItem = Extract<TooltipComponentFormatterCallbackParams, unknown[]>[number];

interface BuildTooltipFormatterParams {
    signals: readonly TimeSeriesSignal[];
    formatX: (x: number) => string;
}

/** Shows the formatted x, then the value of each signal and the markers at that x. */
export function buildTooltipFormatter({ signals, formatX }: BuildTooltipFormatterParams) {
    const unitsBySignalId = new Map(signals.map((signal) => [signal.id, signal.unit]));

    const formatRow = (item: TooltipItem, x: number): string[] => {
        const point = readPoint(item.value);
        if (point === undefined) return [];
        const [itemX, y] = point;
        const marker = item.marker ?? '';
        const isMarker = item.seriesId?.startsWith(MARKER_SERIES_PREFIX) ?? false;
        if (isMarker) return itemX === x ? [`${marker} ${escape(item.name)}`] : [];
        if (y === null) return [];
        const unit = item.seriesId === undefined ? undefined : unitsBySignalId.get(item.seriesId);
        const value = unit ? `${formatFloat(y)} ${unit}` : formatFloat(y);
        return [`${marker} ${escape(item.seriesName)}: <b>${escape(value)}</b>`];
    };

    return (params: TooltipComponentFormatterCallbackParams): string => {
        const items = Array.isArray(params) ? params : [params];
        const x = items.length === 0 ? undefined : readAxisValue(items[0]);
        if (x === undefined) return '';
        const rows = items.flatMap((item) => formatRow(item, x));
        return [`<b>${escape(formatX(x))}</b>`, ...rows].join('<br/>');
    };
}

/** Axis tooltips add the hovered x as `axisValue`, which the ECharts types do not declare. */
function readAxisValue(item: TooltipItem): number | undefined {
    return 'axisValue' in item && typeof item.axisValue === 'number' ? item.axisValue : undefined;
}

function readPoint(value: unknown): [number, number | null] | undefined {
    if (!Array.isArray(value)) return undefined;
    const [x, y] = value;
    if (typeof x !== 'number') return undefined;
    return [x, typeof y === 'number' ? y : null];
}
