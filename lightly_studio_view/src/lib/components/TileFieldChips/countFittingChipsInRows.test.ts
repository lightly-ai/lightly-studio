import { describe, expect, it } from 'vitest';
import { countFittingChipsInRows } from './countFittingChipsInRows';

const layout = { rowWidth: 160, moreChipWidth: 26, gap: 4, maxRows: 2 };

describe('countFittingChipsInRows', () => {
    it('fits every chip that wraps into the rows, with no room kept for +N', () => {
        expect(countFittingChipsInRows({ ...layout, chipWidths: [80, 65, 90] })).toBe(3);
    });

    it('keeps room for +N at the end of the last row when some chips do not fit', () => {
        expect(countFittingChipsInRows({ ...layout, chipWidths: [80, 65, 90, 70] })).toBe(3);
    });

    it('wraps +N into a free row instead of folding a chip that fits', () => {
        const narrowLayout = { rowWidth: 100, moreChipWidth: 20, gap: 4, maxRows: 2 };
        expect(countFittingChipsInRows({ ...narrowLayout, chipWidths: [48, 48, 100, 100] })).toBe(
            2
        );
    });

    it('keeps the first chip when even it does not fit, so it truncates', () => {
        expect(countFittingChipsInRows({ ...layout, maxRows: 1, chipWidths: [200, 200] })).toBe(1);
    });

    it('fits no chip when there are none', () => {
        expect(countFittingChipsInRows({ ...layout, chipWidths: [] })).toBe(0);
    });
});
