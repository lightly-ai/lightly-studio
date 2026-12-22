import { describe, expect, it } from 'vitest';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import type { ProjectedPoints } from './projectionCache';
import { estimateStrokeGround, selectPointsUnderBrush } from './brushSelection';

const center = { x: 100, y: 100 };

const batch = (points: number[][]): PointBatch => ({
    positions: new Float32Array(points.flat()),
    intensities: new Float32Array(points.length),
    count: points.length
});

/** Each entry is [screen x, screen y, depth]. */
const projectedPoints = (screen: number[][]): ProjectedPoints => ({
    screen: new Float32Array(screen.flat()),
    count: screen.length
});

describe('selectPointsUnderBrush', () => {
    it('selects only points within the radius', () => {
        const points = batch([
            [0, 0, 1],
            [0, 0, 1],
            [0, 0, 1]
        ]);
        const projected = projectedPoints([
            [105, 100, 10],
            [100, 119, 10],
            [121, 100, 10]
        ]);

        expect(
            selectPointsUnderBrush(points, projected, { center, radiusPx: 20, groundZ: null })
        ).toEqual([0, 1]);
    });

    it('drops ground points', () => {
        const points = batch([
            [0, 0, 0.1],
            [0, 0, 0.2]
        ]);
        const projected = projectedPoints([
            [100, 100, 10],
            [100, 100, 10]
        ]);

        expect(
            selectPointsUnderBrush(points, projected, { center, radiusPx: 20, groundZ: 0 })
        ).toEqual([1]);
        expect(
            selectPointsUnderBrush(points, projected, { center, radiusPx: 20, groundZ: null })
        ).toEqual([0, 1]);
    });

    it('keeps the depth band behind the nearest point', () => {
        const points = batch([
            [0, 0, 1],
            [0, 0, 1],
            [0, 0, 1]
        ]);
        const projected = projectedPoints([
            [100, 100, 10],
            [100, 100, 11.9],
            [100, 100, 12.1]
        ]);

        expect(
            selectPointsUnderBrush(points, projected, { center, radiusPx: 20, groundZ: null })
        ).toEqual([0, 1]);
    });

    it('ignores points behind the camera', () => {
        const points = batch([
            [0, 0, 1],
            [0, 0, 1]
        ]);
        const projected = projectedPoints([
            [NaN, 100, 1],
            [100, 100, 10]
        ]);

        expect(
            selectPointsUnderBrush(points, projected, { center, radiusPx: 20, groundZ: null })
        ).toEqual([1]);
    });
});

describe('estimateStrokeGround', () => {
    const layer = Array.from({ length: 20 }, (_, index) => [index * 0.1, 0, 0]);

    it('returns undefined when no point is under the brush', () => {
        const projected = projectedPoints(layer.map(() => [300, 300, 10]));

        expect(estimateStrokeGround(batch(layer), projected, center, 20)).toBeUndefined();
    });

    it('returns the ground height around the nearest point under the brush', () => {
        const projected = projectedPoints(layer.map(() => [100, 100, 10]));

        expect(estimateStrokeGround(batch(layer), projected, center, 20)).toBe(0);
    });

    it('takes the ground around the first of several equally near points', () => {
        const points = batch([
            [0, 0, 5],
            [10, 0, 5],
            ...Array.from({ length: 10 }, (_, index) => [index * 0.1, 0, 1]),
            ...Array.from({ length: 10 }, (_, index) => [10 + index * 0.1, 0, 2])
        ]);
        const projected = projectedPoints([
            [100, 100, 10],
            [100, 100, 10],
            ...Array.from({ length: 20 }, () => [300, 300, 10])
        ]);

        expect(estimateStrokeGround(points, projected, center, 20)).toBe(1);
    });

    it('returns null when no ground is found around the point', () => {
        const sparse = batch([[0, 0, 1]]);
        const projected = projectedPoints([[100, 100, 10]]);

        expect(estimateStrokeGround(sparse, projected, center, 20)).toBeNull();
    });
});
