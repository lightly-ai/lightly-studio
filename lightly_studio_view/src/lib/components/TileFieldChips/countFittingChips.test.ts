import { describe, expect, it } from 'vitest';
import { countFittingChips } from './countFittingChips';

describe('countFittingChips', () => {
    it('fits every chip when the row is wide enough, with no room kept for +N', () => {
        expect(
            countFittingChips({ chipWidths: [80, 65, 90], available: 243, moreWidth: 30, gap: 4 })
        ).toBe(3);
    });

    it('keeps room for +N when some chips do not fit', () => {
        expect(
            countFittingChips({ chipWidths: [80, 65, 90], available: 180, moreWidth: 30, gap: 4 })
        ).toBe(2);
    });

    it('keeps the first chip when even it does not fit, so it truncates', () => {
        expect(
            countFittingChips({ chipWidths: [80, 65], available: 60, moreWidth: 30, gap: 4 })
        ).toBe(1);
    });

    it('fits no chip when there are none', () => {
        expect(countFittingChips({ chipWidths: [], available: 180, moreWidth: 30, gap: 4 })).toBe(
            0
        );
    });
});
