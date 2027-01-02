import { get } from 'svelte/store';
import { describe, expect, it } from 'vitest';
import type { BoundingBox } from '#lib/types.ts';
import { usePendingShapes } from './usePendingShapes';

const BOX_A = { x: 10, y: 20, width: 30, height: 40 };
const BOX_B = { x: 50, y: 20, width: 30, height: 40 };

const shownShapes = (pending: ReturnType<typeof usePendingShapes<BoundingBox>>) =>
    get(pending.shapes).map((pendingShape) => pendingShape.shape);

describe('usePendingShapes', () => {
    it('keeps the drawn box until the created annotation is in the sample data', () => {
        const pending = usePendingShapes<BoundingBox>();

        const token = pending.start(BOX_A);
        // Sample data without the new annotation must not hide the box.
        pending.sync(['other']);
        expect(shownShapes(pending)).toEqual([BOX_A]);

        pending.created(token, 'new-annotation');
        pending.sync(['other']);
        expect(shownShapes(pending)).toEqual([BOX_A]);

        pending.sync(['other', 'new-annotation']);
        expect(shownShapes(pending)).toEqual([]);
    });

    it('keeps two overlapping creations apart', () => {
        const pending = usePendingShapes<BoundingBox>();
        const tokenA = pending.start(BOX_A);
        const tokenB = pending.start(BOX_B);

        pending.created(tokenA, 'a');
        expect(shownShapes(pending)).toEqual([BOX_A, BOX_B]);
        pending.created(tokenB, 'b');

        pending.sync(['a']);
        expect(shownShapes(pending)).toEqual([BOX_B]);
        pending.sync(['a', 'b']);
        expect(shownShapes(pending)).toEqual([]);
    });

    it('hides only the failed box when a creation fails while another is pending', () => {
        const pending = usePendingShapes<BoundingBox>();
        const tokenA = pending.start(BOX_A);
        const tokenB = pending.start(BOX_B);

        pending.clear(tokenA);

        expect(shownShapes(pending)).toEqual([BOX_B]);
        pending.created(tokenB, 'b');
        pending.sync(['b']);
        expect(shownShapes(pending)).toEqual([]);
    });

    it('tells whether a newer box was started', () => {
        const pending = usePendingShapes<BoundingBox>();
        const tokenA = pending.start(BOX_A);
        expect(pending.isNewest(tokenA)).toBe(true);

        const tokenB = pending.start(BOX_B);

        expect(pending.isNewest(tokenA)).toBe(false);
        expect(pending.isNewest(tokenB)).toBe(true);
    });

    it('hides every box on clearAll, and none of them is the newest', () => {
        const pending = usePendingShapes<BoundingBox>();
        pending.start(BOX_A);
        const tokenB = pending.start(BOX_B);

        pending.clearAll();

        expect(shownShapes(pending)).toEqual([]);
        expect(pending.isNewest(tokenB)).toBe(false);
    });
});
