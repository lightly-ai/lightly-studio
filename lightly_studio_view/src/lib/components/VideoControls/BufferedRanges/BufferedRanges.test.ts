import { describe, it, expect } from 'vitest';
import { render } from '@testing-library/svelte';
import BufferedRanges from './BufferedRanges.svelte';

const defaultProps = {
    ranges: [
        { startS: 0, endS: 5 },
        { startS: 10, endS: 12 }
    ],
    durationS: 20
};

describe('BufferedRanges', () => {
    it('positions each loaded range on the track', () => {
        const { getAllByTestId } = render(BufferedRanges, { props: defaultProps });

        const bars = getAllByTestId('buffered-range');
        expect(bars.map((bar) => [bar.style.left, bar.style.width])).toEqual([
            ['0%', '25%'],
            ['50%', '10%']
        ]);
    });

    it('shows nothing before the duration is known', () => {
        const { queryAllByTestId } = render(BufferedRanges, {
            props: { ...defaultProps, durationS: 0 }
        });

        expect(queryAllByTestId('buffered-range')).toHaveLength(0);
    });
});
