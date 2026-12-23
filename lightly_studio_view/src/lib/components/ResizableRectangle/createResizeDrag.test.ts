import type { BoundingBox } from '#lib/types.ts';
import { describe, expect, it, vi } from 'vitest';
import { createResizeDrag } from './createResizeDrag';

const START_BBOX: BoundingBox = { x: 10, y: 20, width: 40, height: 30 };

const resizeBy = (handle: string, dx: number, dy: number, startBbox = START_BBOX) => {
    const onResize = vi.fn();
    const behavior = createResizeDrag({ handle, getCurrentBbox: () => startBbox, onResize });
    const handleElement = document.createElement('div');
    behavior.on('start')?.call(handleElement, {}, undefined);
    behavior.on('drag')?.call(handleElement, { x: dx, y: dy, subject: { x: 0, y: 0 } }, undefined);
    return onResize.mock.calls[0][0];
};

describe('createResizeDrag', () => {
    it.each([
        ['nw', { x: 15, y: 27, width: 35, height: 23 }],
        ['ne', { x: 10, y: 27, width: 45, height: 23 }],
        ['sw', { x: 15, y: 20, width: 35, height: 37 }],
        ['se', { x: 10, y: 20, width: 45, height: 37 }],
        ['n', { x: 10, y: 27, width: 40, height: 23 }],
        ['s', { x: 10, y: 20, width: 40, height: 37 }],
        ['w', { x: 15, y: 20, width: 35, height: 30 }],
        ['e', { x: 10, y: 20, width: 45, height: 30 }]
    ])('moves only the edges of the %s handle', (handle, expected) => {
        expect(resizeBy(handle, 5, 7)).toEqual(expected);
    });

    it('keeps the opposite edges fixed when the box gets too small from the top left', () => {
        expect(resizeBy('nw', 100, 100)).toEqual({ x: 49, y: 49, width: 1, height: 1 });
    });

    it('keeps the position when the box gets too small from the bottom right', () => {
        expect(resizeBy('se', -100, -100)).toEqual({ x: 10, y: 20, width: 1, height: 1 });
    });

    it('enlarges a box below the minimum size on the axis that does not move', () => {
        const thinBbox = { x: 10, y: 20, width: 0.4, height: 30 };
        expect(resizeBy('s', 0, 5, thinBbox)).toEqual({ x: 10, y: 20, width: 1, height: 35 });
    });

    it('rounds the resized box to whole pixels', () => {
        expect(resizeBy('se', 2.4, 2.6)).toEqual({ x: 10, y: 20, width: 42, height: 33 });
    });
});
