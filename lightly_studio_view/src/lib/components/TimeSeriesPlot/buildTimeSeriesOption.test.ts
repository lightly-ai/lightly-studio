import { describe, expect, it } from 'vitest';
import { buildTimeSeriesOption, getChartGroups } from './buildTimeSeriesOption';
import type { TimeSeriesSignal } from './types';

interface MarkLineShape {
    lineStyle?: { type?: string };
    data: { xAxis?: number; yAxis?: number; markerId?: string }[];
}
interface SeriesShape {
    id: string;
    type: string;
    xAxisIndex: number;
    connectNulls?: boolean;
    data: (number | null)[][] | { value: (number | null)[]; markerId: string }[];
    markLine?: MarkLineShape;
    markArea?: { data: [{ xAxis: number; markerId?: string }, { xAxis: number }][] };
}

const sig = (id: string, groupId?: string, threshold?: number): TimeSeriesSignal => ({
    id,
    label: id,
    groupId,
    threshold,
    points: [
        { x: 0, y: 1 },
        { x: 1, y: null },
        { x: 2, y: 3 }
    ]
});

const asArray = <T>(value: T | T[] | undefined): T[] =>
    value === undefined ? [] : Array.isArray(value) ? value : [value];

const seriesOf = (option: ReturnType<typeof buildTimeSeriesOption>): SeriesShape[] =>
    asArray(option.series) as unknown as SeriesShape[];

const markerSeriesOf = (option: ReturnType<typeof buildTimeSeriesOption>): SeriesShape[] =>
    seriesOf(option).filter((series) => series.id.startsWith('markers:'));

describe('getChartGroups', () => {
    it('puts signals of one group in one chart and others in their own', () => {
        const charts = getChartGroups(
            [sig('ax', 'acc'), sig('ay', 'acc'), sig('speed')],
            [{ id: 'acc', label: 'Acceleration', unit: 'm/s²' }]
        );

        expect(charts.map((c) => c.signalIds)).toEqual([['ax', 'ay'], ['speed']]);
        expect(charts[0]).toMatchObject({ label: 'Acceleration', unit: 'm/s²' });
        expect(charts[1]).toMatchObject({ id: 'signal:speed', label: 'speed' });
    });

    it('falls back to the first signal of a group without a group entry', () => {
        const first = { ...sig('ax', 'acc'), label: 'ax', unit: 'm/s²' };

        const charts = getChartGroups([first, sig('ay', 'acc')], []);

        expect(charts).toEqual([{ id: 'acc', label: 'ax', unit: 'm/s²', signalIds: ['ax', 'ay'] }]);
    });
});

describe('buildTimeSeriesOption', () => {
    it('creates one grid per chart with linked x axes', () => {
        const option = buildTimeSeriesOption({ signals: [sig('a', 'g1'), sig('b', 'g2')] });
        const xAxes = asArray(option.xAxis) as { min: number; max: number; gridIndex: number }[];

        expect(asArray(option.grid)).toHaveLength(2);
        expect(asArray(option.yAxis)).toHaveLength(2);
        expect(xAxes.map((axis) => [axis.gridIndex, axis.min, axis.max])).toEqual([
            [0, 0, 2],
            [1, 0, 2]
        ]);
        expect((asArray(option.dataZoom)[0] as { xAxisIndex: number[] }).xAxisIndex).toEqual([
            0, 1
        ]);
        expect(option.axisPointer).toMatchObject({ link: [{ xAxisIndex: 'all' }] });
    });

    it('gives every grid the same edges whatever the width of its y labels', () => {
        const option = buildTimeSeriesOption({ signals: [sig('a', 'g1'), sig('b', 'g2')] });
        const grids = asArray(option.grid) as {
            left: number;
            right: number;
            outerBoundsMode: string;
        }[];

        expect(new Set(grids.map((grid) => `${grid.left}/${grid.right}`)).size).toBe(1);
        expect(grids.map((grid) => grid.outerBoundsMode)).toEqual(['none', 'none']);
    });

    it('rounds the y labels', () => {
        const option = buildTimeSeriesOption({ signals: [sig('a')] });
        const yAxis = asArray(option.yAxis)[0] as {
            axisLabel: { formatter: (value: number) => string };
        };

        expect(yAxis.axisLabel.formatter(3.6040949535999216)).toBe('3.6');
    });

    it('widens the x axis to a range marker before the first value', () => {
        const option = buildTimeSeriesOption({
            signals: [{ id: 'a', label: 'a', points: [{ x: 8, y: 1 }] }],
            markers: [{ id: 'gap', x: 1, xEnd: 7, label: 'Gap' }]
        });
        const [xAxis] = asArray(option.xAxis) as { min: number; max: number }[];

        expect([xAxis.min, xAxis.max]).toEqual([1, 8]);
    });

    it('widens the x axis to a cursor outside the values', () => {
        const option = buildTimeSeriesOption({ signals: [sig('a')], cursorX: 5 });
        const [xAxis] = asArray(option.xAxis) as { min: number; max: number }[];

        expect([xAxis.min, xAxis.max]).toEqual([0, 5]);
    });

    it('keeps a point marker of an unknown signal out of the x axis', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('a')],
            markers: [{ id: 'm1', x: 9, signalId: 'unknown', label: 'Spike' }]
        });
        const [xAxis] = asArray(option.xAxis) as { min: number; max: number }[];

        expect([xAxis.min, xAxis.max]).toEqual([0, 2]);
    });

    it('breaks the line at null values', () => {
        const option = buildTimeSeriesOption({ signals: [sig('a')] });
        const line = seriesOf(option).find((series) => series.id === 'a');

        expect(line).toMatchObject({ type: 'line', connectNulls: false });
        expect(line?.data).toEqual([
            [0, 1],
            [1, null],
            [2, 3]
        ]);
    });

    it('draws a dashed threshold line', () => {
        const option = buildTimeSeriesOption({ signals: [sig('a', undefined, 2.5)] });
        const line = seriesOf(option).find((series) => series.id === 'a');

        expect(line?.markLine?.lineStyle?.type).toBe('dashed');
        expect(line?.markLine?.data).toEqual([{ yAxis: 2.5 }]);
    });

    it('places a point marker on its signal line', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('a', 'g1'), sig('b', 'g2')],
            markers: [{ id: 'm1', x: 2, signalId: 'b', label: 'Spike', severity: 'error' }]
        });
        const [first, second] = markerSeriesOf(option);

        expect(first.data).toEqual([]);
        expect(second).toMatchObject({ type: 'scatter', id: 'markers:g2', xAxisIndex: 1 });
        expect(second.data).toEqual([expect.objectContaining({ value: [2, 3], markerId: 'm1' })]);
    });

    it('draws a point marker without a signal as a vertical line on every chart', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('a', 'g1'), sig('b', 'g2')],
            markers: [{ id: 'm1', x: 1, label: 'Event' }]
        });

        for (const series of markerSeriesOf(option)) {
            expect(series.markLine?.data).toContainEqual(
                expect.objectContaining({ xAxis: 1, markerId: 'm1' })
            );
        }
    });

    it('draws a range marker as a band on every chart', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('a', 'g1'), sig('b', 'g2')],
            markers: [{ id: 'gap', x: 0, xEnd: 2, signalId: 'a', label: 'Gap' }]
        });
        const markerSeries = markerSeriesOf(option);

        expect(markerSeries).toHaveLength(2);
        for (const series of markerSeries) {
            expect(series.markArea?.data).toEqual([
                [expect.objectContaining({ xAxis: 0, markerId: 'gap' }), { xAxis: 2 }]
            ]);
            expect(series.data).toEqual([]);
        }
    });

    it('draws the cursor on every chart', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('a', 'g1'), sig('b', 'g2')],
            cursorX: 1
        });
        const markerSeries = markerSeriesOf(option);

        expect(markerSeries).toHaveLength(2);
        for (const series of markerSeries) {
            expect(series.markLine?.data).toContainEqual(expect.objectContaining({ xAxis: 1 }));
        }
    });

    it('shows a legend only for charts with several signals', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('ax', 'acc'), sig('ay', 'acc'), sig('speed')]
        });
        const legends = asArray(option.legend) as { data: string[] }[];

        expect(legends.map((legend) => legend.data)).toEqual([['ax', 'ay']]);
    });

    it('formats x labels with formatX', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('a')],
            formatX: (x) => `Frame ${x + 1}`
        });
        const [xAxis] = asArray(option.xAxis) as {
            axisLabel: { formatter: (x: number) => string };
        }[];

        expect(xAxis.axisLabel.formatter(4)).toBe('Frame 5');
    });

    it('passes xMinInterval to every x axis', () => {
        const option = buildTimeSeriesOption({
            signals: [sig('a', 'g1'), sig('b', 'g2')],
            xMinInterval: 1
        });
        const xAxes = asArray(option.xAxis) as { minInterval?: number }[];

        expect(xAxes.map((axis) => axis.minInterval)).toEqual([1, 1]);
    });
});
