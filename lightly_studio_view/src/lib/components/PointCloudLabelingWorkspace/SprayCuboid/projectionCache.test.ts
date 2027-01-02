import { describe, expect, it } from 'vitest';
import { OrthographicCamera, PerspectiveCamera } from 'three';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import { createProjectionCache } from './projectionCache';

const viewport = { left: 0, top: 0, width: 400, height: 400 };

const batch = (points: number[][]): PointBatch => ({
    positions: new Float32Array(points.flat()),
    intensities: new Float32Array(points.length),
    count: points.length
});

function createTopCamera(): OrthographicCamera {
    const camera = new OrthographicCamera(-4, 4, 4, -4, 0.1, 100);
    camera.position.set(0, 0, 10);
    camera.lookAt(0, 0, 0);
    camera.updateMatrixWorld();
    return camera;
}

describe('createProjectionCache', () => {
    it('returns the same projection while points, camera and viewport are unchanged', () => {
        const cache = createProjectionCache();
        const points = batch([[0, 0, 0]]);
        const camera = createTopCamera();

        const first = cache.get(points, camera, viewport);

        expect(cache.get(points, camera, { ...viewport })).toBe(first);
        expect(first.count).toBe(1);
        expect(first.screen[0]).toBeCloseTo(200, 4);
    });

    it('rebuilds when the camera moves', () => {
        const cache = createProjectionCache();
        const points = batch([[0, 0, 0]]);
        const camera = createTopCamera();
        const first = cache.get(points, camera, viewport);

        camera.position.x += 1;
        camera.updateMatrixWorld();
        const second = cache.get(points, camera, viewport);

        expect(second).not.toBe(first);
        expect(second.screen[0]).toBeCloseTo(150, 4);
    });

    it('rebuilds when the viewport width or the points change', () => {
        const cache = createProjectionCache();
        const points = batch([[0, 0, 0]]);
        const camera = createTopCamera();
        const first = cache.get(points, camera, viewport);

        const resized = cache.get(points, camera, { ...viewport, width: 800 });
        const replaced = cache.get(batch([[0, 0, 0]]), camera, { ...viewport, width: 800 });

        expect(resized).not.toBe(first);
        expect(resized.screen[0]).toBeCloseTo(400, 4);
        expect(replaced).not.toBe(resized);
    });

    it('marks a point behind the camera with NaN', () => {
        const camera = new PerspectiveCamera(90, 1, 0.1, 100);
        camera.up.set(0, 0, 1);
        camera.lookAt(1, 0, 0);
        camera.updateMatrixWorld();

        const projected = createProjectionCache().get(
            batch([
                [-5, 0, 0],
                [5, 0, 0]
            ]),
            camera,
            viewport
        );

        expect(projected.screen[0]).toBeNaN();
        expect(projected.screen[3]).not.toBeNaN();
    });
});
