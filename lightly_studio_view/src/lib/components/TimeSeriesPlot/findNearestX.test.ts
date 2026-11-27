import { describe, expect, it } from 'vitest';
import { findNearestX } from './findNearestX';

const signal = (xs: number[]) => ({
    id: 'a',
    label: 'a',
    points: xs.map((x) => ({ x, y: null }))
});

describe('findNearestX', () => {
    it('returns the nearest x over all signals', () => {
        expect(findNearestX([signal([0, 4]), signal([10])], 7.4)).toBe(10);
        expect(findNearestX([signal([0, 4]), signal([10])], 1.9)).toBe(0);
    });

    it('returns the given x when there is no data', () => {
        expect(findNearestX([], 2.5)).toBe(2.5);
    });
});
