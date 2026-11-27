import type { TimeSeriesGroup, TimeSeriesSignal } from './types';

/** One chart of the plot: a group of signals, or a single signal without a group. */
export interface ChartGroup {
    id: string;
    label: string;
    unit?: string;
    signalIds: string[];
}

/** Returns the charts of the plot in the order of their first signal. */
export function getChartGroups(
    signals: readonly TimeSeriesSignal[],
    groups: readonly TimeSeriesGroup[] = []
): ChartGroup[] {
    const groupsById = new Map(groups.map((group) => [group.id, group]));
    const charts = new Map<string, ChartGroup>();
    for (const signal of signals) {
        const chartId = signal.groupId ?? `signal:${signal.id}`;
        const chart = charts.get(chartId);
        if (chart) {
            chart.signalIds.push(signal.id);
            continue;
        }
        const group = signal.groupId === undefined ? undefined : groupsById.get(signal.groupId);
        charts.set(chartId, {
            id: chartId,
            label: group?.label ?? signal.label,
            unit: group ? group.unit : signal.unit,
            signalIds: [signal.id]
        });
    }
    return [...charts.values()];
}

/** Returns the chart title with the unit, e.g. "Speed (m/s)". */
export function formatChartTitle(chart: Pick<ChartGroup, 'label' | 'unit'>): string {
    return chart.unit ? `${chart.label} (${chart.unit})` : chart.label;
}
