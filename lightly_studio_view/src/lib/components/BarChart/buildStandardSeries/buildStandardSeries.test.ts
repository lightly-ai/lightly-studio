import { describe, expect, it } from 'vitest';
import { buildStandardSeries } from './buildStandardSeries';

const identity = (count: number) => count;

describe('buildStandardSeries', () => {
    it('returns raw values for bars without selection or filter state', () => {
        const [series] = buildStandardSeries(
            [
                { label: 'dog', count: 3 },
                { label: 'cat', count: 2 }
            ],
            false,
            identity
        );

        expect(series.data).toEqual([3, 2]);
    });

    it('fades bars that are not selectable in the background and the foreground', () => {
        const [background, foreground] = buildStandardSeries(
            [{ label: 'dog', count: 10, filteredCount: 4, selectable: false }],
            true,
            identity
        );

        expect(background.data).toEqual([
            { value: 10, itemStyle: { color: '#374151', opacity: 0.45 } }
        ]);
        expect(foreground.data).toEqual([
            { value: 4, itemStyle: { color: 'rgba(59,217,159,0.85)', opacity: 0.45 } }
        ]);
    });
});
