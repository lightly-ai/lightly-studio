import { describe, expect, it } from 'vitest';
import { getReadableTextColor } from './getReadableTextColor';

describe('getReadableTextColor', () => {
    it('gives black text on a light fill and white text on a dark fill', () => {
        expect(getReadableTextColor('rgba(255, 220, 0, 1)')).toBe('black');
        expect(getReadableTextColor('rgb(200, 200, 200)')).toBe('black');
        expect(getReadableTextColor('rgba(18, 52, 86, 1)')).toBe('white');
        expect(getReadableTextColor('rgb(220, 0, 0)')).toBe('white');
    });

    it('gives white text for a color in another format', () => {
        expect(getReadableTextColor('#ffffff')).toBe('white');
    });
});
