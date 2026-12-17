import { describe, expect, it } from 'vitest';
import { showsEgoRangeNotice } from './showsEgoRangeNotice';

describe('showsEgoRangeNotice', () => {
    it('shows the notice in the 3D view', () => {
        expect(showsEgoRangeNotice('perspective', null)).toBe(true);
    });

    it('shows the notice in the expanded Top view', () => {
        expect(showsEgoRangeNotice('top', 'top')).toBe(true);
    });

    it('does not show the notice in a Top view that is not expanded', () => {
        expect(showsEgoRangeNotice('top', null)).toBe(false);
        expect(showsEgoRangeNotice('top', 'side')).toBe(false);
    });

    it('does not show the notice in the Side and Front views', () => {
        expect(showsEgoRangeNotice('side', 'side')).toBe(false);
        expect(showsEgoRangeNotice('front', 'front')).toBe(false);
    });
});
