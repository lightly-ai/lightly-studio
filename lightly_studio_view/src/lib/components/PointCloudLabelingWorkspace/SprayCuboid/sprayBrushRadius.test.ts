import { describe, expect, it } from 'vitest';
import { stepBrushRadius } from './sprayBrushRadius';

describe('stepBrushRadius', () => {
    it('steps by one step and stays within the limits', () => {
        expect(stepBrushRadius(20, 1)).toBe(25);
        expect(stepBrushRadius(100, 1)).toBe(100);
        expect(stepBrushRadius(5, -1)).toBe(5);
        expect(stepBrushRadius(7, -1)).toBe(5);
    });
});
