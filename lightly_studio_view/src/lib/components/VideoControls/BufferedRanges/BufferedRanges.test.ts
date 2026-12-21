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
    it('shows one bar for each loaded range', () => {
        const { getAllByTestId } = render(BufferedRanges, { props: defaultProps });

        expect(getAllByTestId('buffered-range')).toHaveLength(defaultProps.ranges.length);
    });

    it('shows nothing before the duration is known', () => {
        const { queryAllByTestId } = render(BufferedRanges, {
            props: { ...defaultProps, durationS: 0 }
        });

        expect(queryAllByTestId('buffered-range')).toHaveLength(0);
    });
});
