import { describe, expect, it } from 'vitest';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import { createSpraySelection } from './spraySelection.svelte';

const VIEW = { yaw: 0, origin: [0, 0] } as const;

function createBatch(positions: number[]): PointBatch {
    return { positions: new Float32Array(positions), count: positions.length / 3 } as PointBatch;
}

/** Points on the surface of a 4 x 2 x 1.5 box, at least ten. */
function createBoxSurfaceBatch(): PointBatch {
    const positions: number[] = [];
    for (let x = 0; x <= 4; x += 1) {
        for (let y = 0; y <= 2; y += 1) {
            positions.push(x, y, 0, x, y, 1.5);
        }
    }
    return createBatch(positions);
}

/** Like the box surface, but each point is raised by its distance along the slope, so that no ten points form a ground layer. */
function createSlopedBoxSurfaceBatch(): PointBatch {
    const positions: number[] = [];
    for (let x = 0; x <= 4; x += 1) {
        for (let y = 0; y <= 2; y += 1) {
            const slope = (x + y) * 0.2;
            positions.push(x, y, slope, x, y, 1.5 + slope);
        }
    }
    return createBatch(positions);
}

function createSelection(batch: PointBatch) {
    const selection = createSpraySelection();
    selection.setPoints(batch);
    return selection;
}

describe('createSpraySelection', () => {
    it.each([
        { name: 'a later stroke is lower', first: 0.3, second: -0.1 },
        { name: 'the first stroke is lower', first: -0.1, second: 0.3 },
        { name: 'the first stroke finds no ground', first: null, second: -0.1 },
        { name: 'a later stroke finds no ground', first: -0.1, second: null }
    ])(
        'puts the box on the lowest stroke ground without ground under it when $name',
        ({ first, second }) => {
            // The lowest selected point is at z = 0.
            const selection = createSelection(createSlopedBoxSurfaceBatch());
            const indices = [...selection.mask.keys()];

            selection.apply(indices.slice(0, 15), 'add', VIEW, first);
            selection.apply(indices.slice(15), 'add', VIEW, second);

            const box = selection.previewBox!;
            expect(box.center[2] - box.size[2] / 2).toBeCloseTo(-0.1);
        }
    );

    it('puts the box on the ground under it, not on the lower ground of a stroke', () => {
        // The points at z = 0 are the ground under the box.
        const selection = createSelection(createBoxSurfaceBatch());

        selection.apply([...selection.mask.keys()], 'add', VIEW, -0.3);

        const box = selection.previewBox!;
        expect(box.center[2] - box.size[2] / 2).toBeCloseTo(0);
    });

    it('does not use the ground of an erase stroke', () => {
        const selection = createSelection(createBoxSurfaceBatch());

        selection.apply([...selection.mask.keys()], 'add', VIEW, 0);
        selection.apply([0], 'remove', VIEW, -0.1);

        const box = selection.previewBox!;
        expect(box.center[2] - box.size[2] / 2).toBeCloseTo(0);
    });

    it('collects the selected positions once per version', () => {
        const selection = createSelection(createBatch([0, 0, 0, 1, 0, 0]));
        const dispose = $effect.root(() => {
            selection.apply([0], 'add', VIEW, null);
            const positions = selection.getSelectedPositions();
            expect(selection.getSelectedPositions()).toBe(positions);

            selection.apply([1], 'add', VIEW, null);
            expect(selection.getSelectedPositions()).toEqual(new Float32Array([0, 0, 0, 1, 0, 0]));
        });
        dispose();
    });

    it('adds and removes points', () => {
        const selection = createSelection(createBatch([0, 0, 0, 1, 0, 0, 2, 0, 0]));

        selection.apply([0, 2], 'add', VIEW, null);
        expect(selection.count).toBe(2);
        expect(selection.mask[2]).toBe(1);

        selection.apply([2], 'remove', VIEW, null);
        expect(selection.count).toBe(1);

        selection.apply([0], 'add', VIEW, null);
        expect(selection.count).toBe(1);
        expect(selection.getSelectedPositions()).toEqual(new Float32Array([0, 0, 0]));
    });

    it('ignores strokes that change nothing', () => {
        const selection = createSelection(createBatch([0, 0, 0, 1, 0, 0]));
        const versionBefore = selection.version;

        selection.apply([], 'add', VIEW, 0);
        selection.apply([1], 'remove', VIEW, 0);
        selection.apply([0.5, -1, 7], 'add', VIEW, 0);

        expect(selection.count).toBe(0);
        expect(selection.version).toBe(versionBefore);
    });

    it('clears when the points change', () => {
        const batch = createBatch([0, 0, 0, 1, 0, 0]);
        const selection = createSelection(batch);
        selection.apply([0], 'add', VIEW, null);

        selection.setPoints(batch);
        expect(selection.count).toBe(1);

        selection.setPoints(createBatch([0, 0, 0, 1, 0, 0]));
        expect(selection.count).toBe(0);

        selection.setPoints(undefined);
        const versionBefore = selection.version;
        selection.apply([0], 'add', VIEW, null);
        expect(selection.count).toBe(0);
        expect(selection.version).toBe(versionBefore);
    });

    it('fits the preview box', () => {
        const batch = createBoxSurfaceBatch();
        const selection = createSelection(batch);
        expect(selection.previewBox).toBeNull();

        selection.apply([0, 1, 2, 3], 'add', VIEW, null);
        expect(selection.previewBox).toBeNull();

        selection.apply(
            Array.from({ length: batch.count }, (_, index) => index),
            'add',
            VIEW,
            null
        );
        expect(selection.previewBox).not.toBeNull();
        expect(selection.getSelectedPositions().length).toBe(batch.count * 3);
    });

    it('forgets the ground when erasing removes the last point', () => {
        const batch = createBoxSurfaceBatch();
        const selection = createSelection(batch);
        const indices = Array.from({ length: batch.count }, (_, index) => index);

        selection.apply(indices, 'add', VIEW, -0.2);
        selection.apply(indices, 'remove', VIEW, 5);
        expect(selection.count).toBe(0);
        expect(selection.previewBox).toBeNull();

        selection.apply(indices, 'add', VIEW, 0);
        const box = selection.previewBox!;
        expect(box.center[2] - box.size[2] / 2).toBeCloseTo(0);
    });

    it('resets count, ground and preview on clear', () => {
        const batch = createBoxSurfaceBatch();
        const selection = createSelection(batch);
        selection.apply(
            Array.from({ length: batch.count }, (_, index) => index),
            'add',
            VIEW,
            -0.2
        );
        const versionBefore = selection.version;

        selection.clear();

        expect(selection.count).toBe(0);
        expect(selection.previewBox).toBeNull();
        expect(selection.version).toBeGreaterThan(versionBefore);

        selection.apply(
            Array.from({ length: batch.count }, (_, index) => index),
            'add',
            VIEW,
            0
        );
        const box = selection.previewBox!;
        expect(box.center[2] - box.size[2] / 2).toBeCloseTo(0);
    });
});
