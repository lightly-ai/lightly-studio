import { flushSync } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import { SPRAY_BRUSH_RADIUS } from '../sprayBrushRadius';
import { useSprayCuboid, type SprayCuboid } from './useSprayCuboid.svelte';

const STORAGE_KEY = 'lightlyStudio_pointCloudSprayBrushRadius';
const VIEW = { yaw: 0, origin: [0, 0] } as const;

/** Points on the surface of a 4 x 2 x 1.5 box. */
function createBoxSurfaceBatch(): PointBatch {
    const positions: number[] = [];
    for (let x = 0; x <= 4; x += 1) {
        for (let y = 0; y <= 2; y += 1) positions.push(x, y, 0, x, y, 1.5);
    }
    return { positions: new Float32Array(positions), count: positions.length / 3 } as PointBatch;
}

type CreateCuboid = Parameters<typeof useSprayCuboid>[0]['createCuboid'];

const disposers: (() => void)[] = [];

beforeEach(() => localStorage.clear());
afterEach(() => disposers.splice(0).forEach((dispose) => dispose()));

function setup(createCuboid: CreateCuboid = vi.fn().mockResolvedValue(undefined)) {
    const state = $state({ points: createBoxSurfaceBatch() as PointBatch, isActive: true });
    let spray!: SprayCuboid;
    disposers.push(
        $effect.root(() => {
            spray = useSprayCuboid({
                getPoints: () => state.points,
                getIsActive: () => state.isActive,
                createCuboid
            });
        })
    );
    flushSync();
    return { state, spray, createCuboid };
}

function selectAll(spray: SprayCuboid): void {
    const indices = [...spray.selection.mask.keys()];
    spray.selection.apply(indices, 'add', VIEW, 0);
}

describe('useSprayCuboid', () => {
    it('clears when the tool is inactive', () => {
        const { state, spray } = setup();
        selectAll(spray);
        spray.setErasing(true);

        state.isActive = false;
        flushSync();

        expect(spray.selection.count).toBe(0);
        expect(spray.isErasing).toBe(false);
    });

    it('does not read the frame points while the tool is inactive', () => {
        const state = $state({ points: createBoxSurfaceBatch() as PointBatch, isActive: false });
        const getPoints = vi.fn(() => state.points);
        disposers.push(
            $effect.root(() => {
                useSprayCuboid({
                    getPoints,
                    getIsActive: () => state.isActive,
                    createCuboid: vi.fn()
                });
            })
        );
        flushSync();

        state.points = createBoxSurfaceBatch();
        flushSync();
        expect(getPoints).not.toHaveBeenCalled();

        state.isActive = true;
        flushSync();
        expect(getPoints).toHaveBeenCalled();
    });

    it('clears on a tick change', () => {
        const { state, spray } = setup();
        selectAll(spray);

        state.points = createBoxSurfaceBatch();
        flushSync();

        expect(spray.selection.count).toBe(0);
    });

    it('save creates the preview box and clears after success', async () => {
        const createCuboid = vi.fn<CreateCuboid>(async (_box, onCreated) => {
            await onCreated();
        });
        const { spray } = setup(createCuboid);
        selectAll(spray);
        const previewBox = spray.selection.previewBox;
        expect(previewBox).not.toBeNull();

        await spray.save();

        expect(createCuboid).toHaveBeenCalledOnce();
        expect(createCuboid.mock.calls[0][0]).toEqual(previewBox);
        expect(spray.selection.count).toBe(0);
    });

    it('save does nothing without a preview box', async () => {
        const { spray, createCuboid } = setup();

        await spray.save();

        expect(createCuboid).not.toHaveBeenCalled();
    });

    it('a second save while the first runs creates nothing', () => {
        const createCuboid = vi.fn<CreateCuboid>(() => new Promise(() => undefined));
        const { spray } = setup(createCuboid);
        selectAll(spray);

        void spray.save();
        void spray.save();

        expect(createCuboid).toHaveBeenCalledOnce();
    });

    it('a save does not clear a selection painted while it runs', async () => {
        let finishSave: (() => Promise<void>) | undefined;
        const createCuboid = vi.fn<CreateCuboid>(
            (_box, onCreated) =>
                new Promise((resolve) => {
                    finishSave = async () => {
                        await onCreated();
                        resolve();
                    };
                })
        );
        const { spray } = setup(createCuboid);
        selectAll(spray);
        const pending = spray.save();
        spray.clear();
        selectAll(spray);
        const count = spray.selection.count;

        await finishSave!();
        await pending;

        expect(spray.selection.count).toBe(count);
    });

    it('a cancelled save keeps the selection', async () => {
        const createCuboid = vi.fn<CreateCuboid>().mockResolvedValue(undefined);
        const { spray } = setup(createCuboid);
        selectAll(spray);
        const count = spray.selection.count;

        await spray.save();

        expect(spray.selection.count).toBe(count);
    });

    it.each([
        ['"large"', 20],
        ['0', 5],
        ['1000', 100]
    ])('reads the stored radius %s as %d', (stored, expected) => {
        localStorage.setItem(STORAGE_KEY, stored);

        expect(setup().spray.brushRadius).toBe(expected);
    });

    it('stepBrushRadius changes brushRadius within the limits and persists it', () => {
        const { spray } = setup();
        expect(spray.brushRadius).toBe(SPRAY_BRUSH_RADIUS.initial);

        spray.stepBrushRadius(1);
        expect(spray.brushRadius).toBe(SPRAY_BRUSH_RADIUS.initial + SPRAY_BRUSH_RADIUS.step);
        expect(JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null')).toBe(spray.brushRadius);

        const stepsBelowMin = SPRAY_BRUSH_RADIUS.max / SPRAY_BRUSH_RADIUS.step;
        for (let step = 0; step < stepsBelowMin; step++) spray.stepBrushRadius(-1);
        expect(spray.brushRadius).toBe(SPRAY_BRUSH_RADIUS.min);
    });
});
