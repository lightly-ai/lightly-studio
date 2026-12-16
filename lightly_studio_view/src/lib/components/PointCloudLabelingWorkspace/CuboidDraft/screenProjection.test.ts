import { describe, expect, it } from 'vitest';
import { OrthographicCamera, PerspectiveCamera } from 'three';
import { createScreenProjection } from './screenProjection';

const viewport = { left: 0, top: 0, width: 400, height: 400 };

/** Looks down −Z; spans [-4, 4] on x and y over 400 px: 50 px per meter, pixel (200, 200) is the origin. */
function createTopCamera(): OrthographicCamera {
    const camera = new OrthographicCamera(-4, 4, 4, -4, 0.1, 100);
    camera.position.set(0, 0, 10);
    camera.lookAt(0, 0, 0);
    camera.updateMatrixWorld();
    return camera;
}

/** Sits at the origin and looks along +X. */
function createForwardCamera(): PerspectiveCamera {
    const camera = new PerspectiveCamera(90, 1, 0.1, 100);
    camera.up.set(0, 0, 1);
    camera.lookAt(1, 0, 0);
    camera.updateMatrixWorld();
    return camera;
}

function project(camera: OrthographicCamera | PerspectiveCamera, x: number, y: number, z: number) {
    const out = new Float32Array(3);
    const isVisible = createScreenProjection(camera, viewport).project(x, y, z, out, 0);
    return { isVisible, out };
}

describe('createScreenProjection', () => {
    it('writes the pixel position and the view depth relative to the viewport', () => {
        const camera = createTopCamera();

        const right = project(camera, 1, 0, 0);
        const up = project(camera, 0, 1, 0);

        expect(right.isVisible).toBe(true);
        expect(Array.from(right.out)).toEqual([
            expect.closeTo(250, 4),
            expect.closeTo(200, 4),
            expect.closeTo(10, 4)
        ]);
        expect(Array.from(up.out)).toEqual([
            expect.closeTo(200, 4),
            expect.closeTo(150, 4),
            expect.closeTo(10, 4)
        ]);
    });

    it('writes at the given offset, relative to the viewport origin', () => {
        const out = new Float32Array(6);
        const offsetViewport = { left: 100, top: 20, width: 400, height: 400 };

        createScreenProjection(createTopCamera(), offsetViewport).project(0, 0, 0, out, 3);

        expect(Array.from(out.slice(3))).toEqual([
            expect.closeTo(200, 4),
            expect.closeTo(200, 4),
            expect.closeTo(10, 4)
        ]);
    });

    it('rejects a point behind the camera and gives the depth of one in front', () => {
        const camera = createForwardCamera();

        expect(project(camera, -5, 0, 0).isVisible).toBe(false);
        const inFront = project(camera, 5, 0, 0);
        expect(inFront.isVisible).toBe(true);
        expect(inFront.out[2]).toBeCloseTo(5, 4);
    });

    it('rejects a point outside the column', () => {
        const column = { minXPx: 190, maxXPx: 210 };
        const projection = createScreenProjection(createTopCamera(), viewport, column);
        const out = new Float32Array(3);

        // 50 px per meter: the points are at 200, 250 and 150 px.
        expect(projection.project(0, 3, 0, out, 0)).toBe(true);
        expect(projection.project(1, 0, 0, out, 0)).toBe(false);
        expect(projection.project(-1, 0, 0, out, 0)).toBe(false);
    });

    it('rejects a point behind an orthographic camera', () => {
        const camera = createTopCamera();

        expect(project(camera, 0, 0, 20).isVisible).toBe(false);
        const inFront = project(camera, 0, 0, 0);
        expect(inFront.isVisible).toBe(true);
        expect(inFront.out[2]).toBeCloseTo(10, 4);
    });
});
