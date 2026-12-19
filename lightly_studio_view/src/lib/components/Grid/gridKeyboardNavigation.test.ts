import { describe, expect, it } from 'vitest';
import {
    getArrowKeyTargetIndex,
    getRevealScrollTop,
    getTabStopIndex,
    getVisibleIndexRange,
    isArrowKey
} from './gridKeyboardNavigation';

describe('isArrowKey', () => {
    it('accepts only the four arrow keys', () => {
        expect(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].every(isArrowKey)).toBe(true);
        expect(isArrowKey('Enter')).toBe(false);
        expect(isArrowKey(' ')).toBe(false);
    });
});

describe('getArrowKeyTargetIndex', () => {
    // 3 columns and 8 items: rows [0 1 2] [3 4 5] [6 7].
    const layout = { columnCount: 3, itemCount: 8 };

    it.each([
        ['ArrowRight', 4, 5],
        ['ArrowLeft', 4, 3],
        ['ArrowUp', 4, 1],
        ['ArrowDown', 4, 7],
        ['ArrowRight', 2, 3],
        ['ArrowLeft', 3, 2]
    ] as const)('moves %s from %i to %i', (key, index, expected) => {
        expect(getArrowKeyTargetIndex({ key, index, ...layout })).toBe(expected);
    });

    it.each([
        ['ArrowLeft', 0],
        ['ArrowUp', 2],
        ['ArrowRight', 7],
        ['ArrowDown', 6]
    ] as const)('stays at the edge for %s from %i', (key, index) => {
        expect(getArrowKeyTargetIndex({ key, index, ...layout })).toBeUndefined();
    });

    it('moves down to the last tile from a column that the last row does not have', () => {
        expect(getArrowKeyTargetIndex({ key: 'ArrowDown', index: 5, ...layout })).toBe(7);
    });
});

describe('getVisibleIndexRange', () => {
    const layout = { viewportHeight: 300, cellSize: 100, columnCount: 4, itemCount: 100 };

    it('includes the partially visible rows', () => {
        expect(getVisibleIndexRange({ ...layout, scrollTop: 150 })).toEqual({
            firstIndex: 4,
            lastIndex: 19
        });
    });

    it('includes a row that is visible by less than one pixel', () => {
        expect(getVisibleIndexRange({ ...layout, scrollTop: 0.5 })).toEqual({
            firstIndex: 0,
            lastIndex: 15
        });
    });

    it('excludes a row that starts at the bottom edge', () => {
        expect(getVisibleIndexRange({ ...layout, scrollTop: 0 })).toEqual({
            firstIndex: 0,
            lastIndex: 11
        });
    });

    it('clamps the range to the last item', () => {
        expect(getVisibleIndexRange({ ...layout, itemCount: 6, scrollTop: 0 })).toEqual({
            firstIndex: 0,
            lastIndex: 5
        });
    });

    it('returns undefined before the grid has a layout', () => {
        expect(getVisibleIndexRange({ ...layout, cellSize: 0, scrollTop: 0 })).toBeUndefined();
        expect(getVisibleIndexRange({ ...layout, itemCount: 0, scrollTop: 0 })).toBeUndefined();
    });
});

describe('getRevealScrollTop', () => {
    // Rows of 100px, a 300px viewport that shows rows 2-4 at scroll position 200.
    const layout = { scrollTop: 200, viewportHeight: 300, cellSize: 100, columnCount: 4 };

    it('aligns a row below the viewport with the bottom edge', () => {
        expect(getRevealScrollTop({ ...layout, index: 21 })).toBe(300);
    });

    it('aligns a row above the viewport with the top edge', () => {
        expect(getRevealScrollTop({ ...layout, index: 5 })).toBe(100);
    });

    it('keeps the scroll position for a visible row', () => {
        expect(getRevealScrollTop({ ...layout, index: 13 })).toBe(200);
    });
});

describe('getTabStopIndex', () => {
    const visibleRange = { firstIndex: 8, lastIndex: 19 };

    it('keeps the active tile if it is visible', () => {
        expect(getTabStopIndex({ activeIndex: 12, visibleRange })).toBe(12);
    });

    it('uses the first visible tile if the active tile is out of view', () => {
        expect(getTabStopIndex({ activeIndex: 2, visibleRange })).toBe(8);
        expect(getTabStopIndex({ activeIndex: 40, visibleRange })).toBe(8);
    });

    it('keeps the active tile before the grid has a layout', () => {
        expect(getTabStopIndex({ activeIndex: 3, visibleRange: undefined })).toBe(3);
    });
});
