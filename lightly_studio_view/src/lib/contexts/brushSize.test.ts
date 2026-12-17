import { describe, expect, it } from 'vitest';
import { clampBrushSize } from './brushSize';

describe('clampBrushSize', () => {
    it('keeps the size within 1 to 500 px', () => {
        expect(clampBrushSize(0)).toBe(1);
        expect(clampBrushSize(501)).toBe(500);
        expect(clampBrushSize(37)).toBe(37);
    });

    it('rounds to a whole number', () => {
        expect(clampBrushSize(12.6)).toBe(13);
    });
});
