import { describe, expect, it, vi } from 'vitest';
import { Box3, Euler, OrthographicCamera, PerspectiveCamera, Quaternion, Vector3 } from 'three';
import { fitCameraToBounds, fitCameraToCuboid, followCuboidWithCamera } from './pointCloudCamera';
import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';

describe('fitCameraToBounds', () => {
    it('does nothing when camera is undefined', () => {
        expect(() => fitCameraToBounds(undefined, undefined, new Box3())).not.toThrow();
    });

    it('positions camera from bounds', () => {
        const camera = new PerspectiveCamera();
        const bounds = new Box3(new Vector3(0, 0, 0), new Vector3(20, 0, 0));

        fitCameraToBounds(camera, undefined, bounds);

        expect(camera.position.distanceTo(new Vector3(10, 0, 0))).toBeCloseTo(23.58, 1);
    });

    it('calls lookAt on camera when controls are absent', () => {
        const camera = new PerspectiveCamera();
        const lookAt = vi.spyOn(camera, 'lookAt');

        fitCameraToBounds(camera, undefined, new Box3());

        expect(lookAt).toHaveBeenCalledWith(0, 0, 0);
    });

    it('sets orbit target from bounds when controls are present', () => {
        const camera = new PerspectiveCamera();
        const controls = { enableDamping: false, target: new Vector3(), update: vi.fn() };
        const bounds = new Box3(new Vector3(0, 0, 0), new Vector3(20, 0, 0));

        fitCameraToBounds(camera, controls as never, bounds);

        expect(controls.target.toArray()).toEqual([10, 0, 0]);
    });

    it('calls controls.update when controls are present', () => {
        const camera = new PerspectiveCamera();
        const controls = { enableDamping: false, target: new Vector3(), update: vi.fn() };

        fitCameraToBounds(camera, controls as never, new Box3());

        expect(controls.update).toHaveBeenCalledOnce();
    });

    it('disables damping during update and restores the original value', () => {
        const camera = new PerspectiveCamera();
        const controls = { enableDamping: true, target: new Vector3(), update: vi.fn() };
        let dampingDuringUpdate: boolean | undefined;
        controls.update = vi.fn(() => {
            dampingDuringUpdate = controls.enableDamping;
        });

        fitCameraToBounds(camera, controls as never, new Box3());

        expect(dampingDuringUpdate).toBe(false);
        expect(controls.enableDamping).toBe(true);
    });

    it('preserves enableDamping false when controls start with damping disabled', () => {
        const camera = new PerspectiveCamera();
        const controls = { enableDamping: false, target: new Vector3(), update: vi.fn() };
        let dampingDuringUpdate: boolean | undefined;
        controls.update = vi.fn(() => {
            dampingDuringUpdate = controls.enableDamping;
        });

        fitCameraToBounds(camera, controls as never, new Box3());

        expect(dampingDuringUpdate).toBe(false);
        expect(controls.enableDamping).toBe(false);
        expect(controls.update).toHaveBeenCalledOnce();
    });

    it('fits a top orthographic camera to the horizontal bounds', () => {
        const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
        const bounds = new Box3(new Vector3(0, 0, 0), new Vector3(20, 10, 4));

        fitCameraToBounds(camera, undefined, bounds, 'top');

        expect(camera.position.toArray()).toEqual([10, 5, 44]);
        expect(camera.zoom).toBeCloseTo(0.09);
    });

    it('fits a front orthographic camera to the x/z bounds', () => {
        const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
        const controls = { enableDamping: false, target: new Vector3(), update: vi.fn() };
        const bounds = new Box3(new Vector3(0, 0, 0), new Vector3(4, 20, 10));

        fitCameraToBounds(camera, controls as never, bounds, 'front');

        expect(camera.position.toArray()).toEqual([2, -20, 5]);
        expect(controls.target.toArray()).toEqual([2, 10, 5]);
        expect(camera.zoom).toBeCloseTo(0.18);
    });

    it('fits an orthographic camera to a wide viewport', () => {
        const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
        const bounds = new Box3(new Vector3(0, 0, 0), new Vector3(20, 10, 4));

        fitCameraToBounds(camera, undefined, bounds, 'top', 2);

        expect(camera.left).toBe(-2);
        expect(camera.right).toBe(2);
        expect(camera.zoom).toBeCloseTo(0.18);
    });
});

function createControls(camera: OrthographicCamera) {
    const controls = {
        enableDamping: true,
        target: new Vector3(),
        update: () => camera.lookAt(controls.target)
    };
    return controls;
}

describe('cuboid object views', () => {
    it.each([
        ['top', [0, 0, -1], [0, 1, 0]],
        ['front', [-1, 0, 0], [0, 0, 1]],
        ['side', [0, 1, 0], [0, 0, 1]]
    ] as const)(
        'looks at the faces of a turned cuboid with the %s camera and does not roll it',
        (mode, localDirection, up) => {
            const rotation = new Quaternion().setFromEuler(new Euler(0, 0, 1.2));
            const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
            const controls = createControls(camera);
            const cuboid = {
                ...createAnnotationFixture(),
                center: [10, 20, 30] as const,
                size: [4, 2, 1] as const,
                rotation: rotation.toArray()
            };
            fitCameraToCuboid(camera, controls as never, cuboid, mode, 2);
            const direction = new Vector3(...localDirection).applyQuaternion(rotation);
            expect(camera.getWorldDirection(new Vector3()).distanceTo(direction)).toBeCloseTo(0);
            expect(camera.up.distanceTo(new Vector3(...up))).toBeCloseTo(0);
            expect(controls.target.toArray()).toEqual([
                expect.closeTo(10),
                expect.closeTo(20),
                expect.closeTo(30)
            ]);
            expect(controls.enableDamping).toBe(true);
        }
    );

    it.each([
        ['top', 4, 2],
        ['front', 2, 1],
        ['side', 4, 1]
    ] as const)('fits an unturned cuboid with the %s camera', (mode, width, height) => {
        const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
        const cuboid = { ...createAnnotationFixture(), size: [4, 2, 1] as const };
        fitCameraToCuboid(camera, createControls(camera) as never, cuboid, mode, 2);
        expect(camera.zoom).toBeCloseTo(1.8 / Math.max(height, width / 2, 1));
    });

    it.each([
        ['top', new Euler(0, 0, Math.PI / 2)],
        ['top', new Euler(0.1, -0.86, 2.28)],
        ['front', new Euler(0.1, -0.86, 2.28)],
        ['side', new Euler(0.1, -0.86, 2.28)]
    ] as const)('fits a turned cuboid inside the %s camera: %o', (mode, euler) => {
        const aspect = 2;
        const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
        const rotation = new Quaternion().setFromEuler(euler);
        const cuboid = {
            ...createAnnotationFixture(),
            center: [10, 20, 30] as const,
            size: [4.5, 1.8, 1.5] as const,
            rotation: rotation.toArray()
        };
        fitCameraToCuboid(camera, createControls(camera) as never, cuboid, mode, aspect);
        camera.updateMatrixWorld();
        const half = new Vector3(...cuboid.size).multiplyScalar(0.5);
        const screenCorners = [-1, 1].flatMap((x) =>
            [-1, 1].flatMap((y) =>
                [-1, 1].map((z) =>
                    new Vector3(x * half.x, y * half.y, z * half.z)
                        .applyQuaternion(rotation)
                        .add(new Vector3(...cuboid.center))
                        .project(camera)
                )
            )
        );
        const largestScreenCoordinate = Math.max(
            ...screenCorners.flatMap(({ x, y }) => [Math.abs(x), Math.abs(y)])
        );
        // The fit fills 90% of the viewport along the tighter axis.
        expect(largestScreenCoordinate).toBeCloseTo(0.9);
    });

    it.each(['top', 'front', 'side'] as const)(
        'keeps the %s camera level for a tilted cuboid',
        (mode) => {
            const rotation = new Quaternion().setFromEuler(new Euler(0.1, -0.86, 2.28));
            const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
            const cuboid = { ...createAnnotationFixture(), rotation: rotation.toArray() };
            fitCameraToCuboid(camera, createControls(camera) as never, cuboid, mode, 1);
            const direction = camera.getWorldDirection(new Vector3());
            const worldUp = mode === 'top' ? new Vector3(0, 1, 0) : new Vector3(0, 0, 1);
            const screenRight = new Vector3().crossVectors(direction, camera.up);
            expect(camera.up.dot(direction)).toBeCloseTo(0);
            expect(screenRight.dot(worldUp)).toBeCloseTo(0);
            expect(camera.up.dot(worldUp)).toBeGreaterThan(0);
        }
    );
});

describe('followCuboidWithCamera', () => {
    it('moves the camera with the cuboid center', () => {
        const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
        camera.position.set(1, 2, 10);
        camera.up.set(0, 1, 0);
        const controls = createControls(camera);
        controls.target.set(1, 2, 0);
        const rotation = [0, 0, 0, 1] as const;
        followCuboidWithCamera(
            camera,
            controls as never,
            'top',
            { center: [0, 0, 0], rotation },
            { center: [3, -1, 2], rotation }
        );
        expect(camera.position.toArray()).toEqual([4, 1, 12]);
        expect(controls.target.toArray()).toEqual([4, 1, 2]);
        expect(camera.up.toArray()).toEqual([0, 1, 0]);
        expect(controls.enableDamping).toBe(true);
    });

    it('turns the view with the cuboid without rolling the top view', () => {
        const camera = new OrthographicCamera(-1, 1, 1, -1, 0.1, 1000);
        const cuboid = createAnnotationFixture();
        const controls = createControls(camera);
        fitCameraToCuboid(camera, controls as never, cuboid, 'top', 1);
        const turned = new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), 0.6);
        followCuboidWithCamera(camera, controls as never, 'top', cuboid, {
            ...cuboid,
            rotation: turned.toArray()
        });
        expect(camera.up.distanceTo(new Vector3(0, 1, 0))).toBeCloseTo(0);
        expect(
            camera.getWorldDirection(new Vector3()).distanceTo(new Vector3(0, 0, -1))
        ).toBeCloseTo(0);
    });
});
