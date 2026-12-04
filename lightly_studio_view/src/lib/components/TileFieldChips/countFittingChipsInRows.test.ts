import { describe, expect, it } from 'vitest';
import { countFittingChipsInRows } from './countFittingChipsInRows';

const layout = { available: 160, moreWidth: 30, gap: 4, rows: 2 };

describe('countFittingChipsInRows', () => {
    it('fits every chip that wraps into the rows, with no room kept for +N', () => {
        expect(countFittingChipsInRows({ ...layout, chipWidths: [80, 65, 90] })).toBe(3);
    });

    it('keeps room for +N at the end of the last row when some chips do not fit', () => {
        expect(countFittingChipsInRows({ ...layout, chipWidths: [80, 65, 90, 70] })).toBe(3);
    });

    it('keeps the first chip when even it does not fit, so it truncates', () => {
        expect(countFittingChipsInRows({ ...layout, rows: 1, chipWidths: [200, 200] })).toBe(1);
    });

    it('fits no chip when there are none', () => {
        expect(countFittingChipsInRows({ ...layout, chipWidths: [] })).toBe(0);
    });
});
