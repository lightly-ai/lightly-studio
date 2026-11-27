import { describe, expect, it } from 'vitest';
import type { TooltipComponentFormatterCallbackParams } from 'echarts';
import { buildTooltipFormatter } from './buildTooltipFormatter';

type TooltipItem = Extract<TooltipComponentFormatterCallbackParams, unknown[]>[number];

interface TooltipItemFields {
    axisValue: number;
    seriesId: string;
    seriesName: string;
    name: string;
    marker: string;
    value: (number | null)[];
}

const item = (overrides: Partial<TooltipItemFields>): TooltipItem =>
    ({
        axisValue: 2,
        seriesId: 'speed',
        seriesName: 'Speed',
        name: '',
        marker: '•',
        value: [2, 1.5],
        ...overrides
    }) as unknown as TooltipItem;

describe('buildTooltipFormatter', () => {
    const format = buildTooltipFormatter({
        signals: [{ id: 'speed', label: 'Speed', unit: 'm/s', points: [] }],
        formatX: (x) => `Frame ${x + 1}`
    });

    it('shows the formatted x and the signal values with units', () => {
        expect(format([item({})])).toBe('<b>Frame 3</b><br/>• Speed: <b>1.5 m/s</b>');
    });

    it('shows only the markers at the hovered x', () => {
        const markerAtX = item({ seriesId: 'markers:g', name: 'Spike', value: [2, 1.5] });
        const markerElsewhere = item({ seriesId: 'markers:g', name: 'Far', value: [5, 1] });

        expect(format([markerAtX, markerElsewhere])).toBe('<b>Frame 3</b><br/>• Spike');
    });

    it('skips missing values and escapes names', () => {
        const missing = item({ value: [2, null] });
        const html = item({ seriesId: 'other', seriesName: '<i>x</i>', value: [2, 1] });

        expect(format([missing, html])).toBe('<b>Frame 3</b><br/>• &lt;i&gt;x&lt;/i&gt;: <b>1</b>');
    });
});
