import { describe, expect, it } from 'vitest';
import type { Vector3 } from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';
import { MIN_CUBOID_EXTENT, type CuboidBox } from './cuboidDraft';
import { fitCuboidToSelection, type SelectionFitView } from './fitCuboidToSelection';

type Face = 'front' | 'back' | 'left' | 'right' | 'top';

const ALL_FACES: Face[] = ['front', 'back', 'left', 'right', 'top'];
const SAMPLE_SPACING = 0.1;
const DEGREE = Math.PI / 180;
const defaultView: SelectionFitView = { yaw: 0, origin: [0, 0] };

/** Evenly spaced values from -half to half. */
function spread(half: number): number[] {
    const steps = Math.round((2 * half) / SAMPLE_SPACING);
    return Array.from({ length: steps + 1 }, (_, index) => -half + index * SAMPLE_SPACING);
}

/** Box-local points of one face. */
function sampleFace(face: Face, [halfX, halfY, halfZ]: Vector3): Vector3[] {
    const grid = (halfU: number, halfV: number, toPoint: (u: number, v: number) => Vector3) =>
        spread(halfU).flatMap((u) => spread(halfV).map((v) => toPoint(u, v)));
    const faces: Record<Face, () => Vector3[]> = {
        front: () => grid(halfY, halfZ, (y, z) => [halfX, y, z]),
        back: () => grid(halfY, halfZ, (y, z) => [-halfX, y, z]),
        left: () => grid(halfX, halfZ, (x, z) => [x, halfY, z]),
        right: () => grid(halfX, halfZ, (x, z) => [x, -halfY, z]),
        top: () => grid(halfX, halfY, (x, y) => [x, y, halfZ])
    };
    return faces[face]();
}

function sampleBoxSurface(center: Vector3, size: Vector3, yaw: number, faces = ALL_FACES) {
    const half: Vector3 = [size[0] / 2, size[1] / 2, size[2] / 2];
    const cos = Math.cos(yaw);
    const sin = Math.sin(yaw);
    return faces
        .flatMap((face) => sampleFace(face, half))
        .map(([x, y, z]) => [
            center[0] + x * cos - y * sin,
            center[1] + x * sin + y * cos,
            center[2] + z
        ]);
}

/** 50 points on the center and three concentric rings of a disk with radius 0.3. */
function sampleDisk(center: Vector3): number[][] {
    const rings = [
        { radius: 0.1, count: 7 },
        { radius: 0.2, count: 14 },
        { radius: 0.3, count: 28 }
    ];
    const ringPoints = rings.flatMap(({ radius, count }) =>
        Array.from({ length: count }, (_, index) => {
            const angle = (2 * Math.PI * index) / count;
            return [
                center[0] + radius * Math.cos(angle),
                center[1] + radius * Math.sin(angle),
                center[2]
            ];
        })
    );
    return [[...center], ...ringPoints];
}

/** Points evenly spread over a disk with radius 0.3 on a sunflower spiral. */
function sampleSunflowerDisk(center: Vector3, count: number): number[][] {
    const radius = 0.3;
    const goldenAngle = Math.PI * (3 - Math.sqrt(5));
    return Array.from({ length: count }, (_, index) => {
        const distance = radius * Math.sqrt((index + 0.5) / count);
        const angle = index * goldenAngle;
        return [
            center[0] + distance * Math.cos(angle),
            center[1] + distance * Math.sin(angle),
            center[2]
        ];
    });
}

/** Horizontal grid at each height. The gaps are wider than the clutter split of a drawn box. */
function sampleRings(heights: number[]): number[][] {
    const xs = [-2, -1, 0, 1, 2];
    const ys = [-1, 0, 1];
    return heights.flatMap((z) => xs.flatMap((x) => ys.map((y) => [10 + x, y, z])));
}

const pack = (points: number[][]) => new Float32Array(points.flat());

function fit(points: number[][], groundZ: number | null = 0, view = defaultView): CuboidBox {
    const box = fitCuboidToSelection(pack(points), groundZ, view);
    if (!box) throw new Error('Expected a cuboid.');
    return box;
}

describe('fitCuboidToSelection', () => {
    it('fits an axis-aligned box', () => {
        const box = fit(sampleBoxSurface([10, 0, 1], [4, 2, 2], 0));

        box.center.forEach((value, axis) => expect(value).toBeCloseTo([10, 0, 1][axis], 1));
        box.size.forEach((value, axis) => expect(value).toBeCloseTo([4, 2, 2][axis], 1));
        expect(Math.abs(box.yaw)).toBeLessThan(DEGREE);
    });

    it('fits a rotated box', () => {
        const box = fit(sampleBoxSurface([10, 0, 1], [4, 2, 2], 30 * DEGREE));

        expect(Math.abs(box.yaw - 30 * DEGREE)).toBeLessThan(DEGREE);
        expect(box.size[0]).toBeCloseTo(4, 1);
        expect(box.size[1]).toBeCloseTo(2, 1);
        expect(box.size[2]).toBeCloseTo(2, 1);
    });

    it('fits an L-shape', () => {
        const box = fit(sampleBoxSurface([10, 0, 1], [4, 2, 2], 30 * DEGREE, ['back', 'left']));

        expect(Math.abs(box.yaw - 30 * DEGREE)).toBeLessThan(DEGREE);
        expect(Math.abs(box.size[0] - 4)).toBeLessThan(0.1);
        expect(Math.abs(box.size[1] - 2)).toBeLessThan(0.1);
    });

    it('uses the longer side as length', () => {
        const box = fit(sampleBoxSurface([10, 0, 1], [2, 4, 2], 0));

        expect(box.size[0]).toBeCloseTo(4, 1);
        expect(box.size[1]).toBeCloseTo(2, 1);
        expect(Math.abs(Math.abs(box.yaw) - 90 * DEGREE)).toBeLessThan(DEGREE);
    });

    it('points the heading away from the viewer', () => {
        const box = fit(sampleBoxSurface([-10, 0, 1], [4, 2, 2], 0));

        expect(Math.abs(Math.abs(box.yaw) - Math.PI)).toBeLessThan(DEGREE);
    });

    it('falls back to the view heading for a round blob', () => {
        const view = { yaw: 1, origin: [0, 0] } as const;

        expect(fit(sampleDisk([10, 0, 0.5]), 0, view).yaw).toBe(1);
    });

    it('falls back to the view heading for a sparse irregular blob', () => {
        const view = { yaw: 1, origin: [0, 0] } as const;

        expect(fit(sampleSunflowerDisk([10, 0, 0.5], 50), 0, view).yaw).toBe(1);
    });

    it('falls back to the view heading below 10 points', () => {
        const view = { yaw: 1, origin: [0, 0] } as const;
        const corners = [-2, 2].flatMap((x) =>
            [-1, 1].flatMap((y) => [0.5, 1.5].map((z) => [10 + x, y, z]))
        );

        expect(fit(corners, 0, view).yaw).toBe(1);
    });

    it('ignores a stray point', () => {
        const box = fit([...sampleBoxSurface([10, 0, 1], [4, 2, 2], 0), [20, 5, 1]]);

        expect(box.size[0]).toBeLessThan(4.2);
    });

    it('keeps the full height of sparse rings and snaps the bottom to the ground', () => {
        const box = fit(sampleRings([0.2, 0.9, 1.6]), 0);

        expect(box.center[2] - box.size[2] / 2).toBeCloseTo(0, 5);
        expect(box.center[2] + box.size[2] / 2).toBeCloseTo(1.6, 5);
    });

    it('keeps the full height when the points are far above the ground', () => {
        const box = fit(sampleRings([5, 5.8, 6.6]), 0);

        expect(box.center[2] - box.size[2] / 2).toBeCloseTo(5, 5);
        expect(box.center[2] + box.size[2] / 2).toBeCloseTo(6.6, 5);
    });

    it('keeps the bottom on the lowest point when the ground is above the selection', () => {
        const box = fit(sampleRings([0.2, 0.9, 1.6]), 2);

        expect(box.center[2] - box.size[2] / 2).toBeCloseTo(0.2, 5);
        expect(box.center[2] + box.size[2] / 2).toBeCloseTo(1.6, 5);
    });

    it('snaps to the ground', () => {
        const points = sampleBoxSurface([10, 0, 1.15], [4, 2, 1.7], 0);

        const onGround = fit(points, 0);
        const withoutGround = fit(points, null);

        expect(onGround.center[2] - onGround.size[2] / 2).toBeCloseTo(0, 5);
        expect(withoutGround.center[2] - withoutGround.size[2] / 2).toBeCloseTo(0.3, 5);
    });

    it('keeps the minimum extent', () => {
        const line = Array.from({ length: 10 }, (_, index) => [10 + index * 0.01, 0, 1]);

        const box = fit(line, null);

        box.size.forEach((value) => expect(value).toBeGreaterThanOrEqual(MIN_CUBOID_EXTENT));
    });

    it('returns null below MIN_SPRAY_POINTS', () => {
        const points = pack([
            [0, 0, 0],
            [1, 0, 0],
            [0, 1, 0],
            [1, 1, 0]
        ]);

        expect(fitCuboidToSelection(points, 0, defaultView)).toBeNull();
    });
});
