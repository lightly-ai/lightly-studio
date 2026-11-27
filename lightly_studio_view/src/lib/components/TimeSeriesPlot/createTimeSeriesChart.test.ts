import * as echarts from 'echarts';
import { describe, expect, it } from 'vitest';
import { buildTimeSeriesOption } from './buildTimeSeriesOption';
import { setTimeSeriesOption } from './createTimeSeriesChart';
import type { TimeSeriesSignal } from './types';

const signal = (id: string): TimeSeriesSignal => ({
    id,
    label: id,
    points: [0, 1, 2, 3, 4].map((x) => ({ x, y: x }))
});

const renderChart = () =>
    echarts.init(null, null, { renderer: 'svg', ssr: true, width: 600, height: 400 });

describe('setTimeSeriesOption', () => {
    it('keeps the zoom window when the cursor moves', () => {
        const chart = renderChart();
        setTimeSeriesOption(chart, buildTimeSeriesOption({ signals: [signal('a')], cursorX: 0 }));
        chart.dispatchAction({ type: 'dataZoom', start: 20, end: 60 });

        setTimeSeriesOption(chart, buildTimeSeriesOption({ signals: [signal('a')], cursorX: 3 }));

        const [zoom] = chart.getOption().dataZoom as { start: number; end: number }[];
        expect([zoom.start, zoom.end]).toEqual([20, 60]);
        chart.dispose();
    });

    it('removes the series of a previous option', () => {
        const chart = renderChart();
        setTimeSeriesOption(chart, buildTimeSeriesOption({ signals: [signal('a'), signal('b')] }));

        setTimeSeriesOption(chart, buildTimeSeriesOption({ signals: [signal('a')] }));

        const series = chart.getOption().series as { id: string }[];
        expect(series.map((item) => item.id)).toEqual(['a', 'markers:signal:a']);
        expect(chart.getOption().grid).toHaveLength(1);
        chart.dispose();
    });
});
