import { describe, expect, it } from 'vitest';
import { OrthographicCamera, PerspectiveCamera } from 'three';
import { getSprayView } from './sprayView';

describe('getSprayView', () => {
    it('uses the forward direction of a perspective camera', () => {
        const camera = new PerspectiveCamera();
        camera.up.set(0, 0, 1);
        camera.position.set(3, -4, 2);
        camera.lookAt(3, 10, 0);

        const view = getSprayView(camera);

        expect(view.yaw).toBeCloseTo(Math.PI / 2, 5);
        expect(view.origin).toEqual([3, -4]);
    });

    it('uses screen-up for a camera that looks straight down', () => {
        const camera = new OrthographicCamera(-4, 4, 4, -4, 0.1, 100);
        camera.up.set(1, 0, 0);
        camera.position.set(0, 0, 10);
        camera.lookAt(0, 0, 0);

        expect(getSprayView(camera).yaw).toBeCloseTo(0, 5);
    });
});
