import {
    Box3,
    Quaternion,
    Sphere,
    Vector3,
    type OrthographicCamera,
    type PerspectiveCamera
} from 'three';
import type { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { computeCameraPlacement } from './pointCloudUtils';
import type { CuboidAnnotation } from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';

/** World direction from the target to the camera, and the screen up direction, of each view. */
const ORTHOGRAPHIC_VIEWS = {
    top: { direction: [0, 0, 1], up: [0, 1, 0] },
    side: { direction: [1, 0, 0], up: [0, 0, 1] },
    front: { direction: [0, -1, 0], up: [0, 0, 1] }
} as const;
/** Zoom for a projected extent of 1: the fitted extent fills 90% of the frustum height of 2. */
const FITTED_ZOOM_SCALE = 1.8;
/** Corner signs of a cube centered on the origin. */
const CUBE_CORNER_SIGNS = [-1, 1].flatMap((x) =>
    [-1, 1].flatMap((y) => [-1, 1].map((z) => new Vector3(x, y, z)))
);

export function fitCameraToBounds(
    camera: PerspectiveCamera | OrthographicCamera | undefined,
    controls: OrbitControls | undefined,
    bounds: Box3,
    mode: 'perspective' | 'top' | 'side' | 'front' = 'perspective',
    viewportAspect = 1
): void {
    if (!camera) return;

    if (mode !== 'perspective') {
        fitOrthographicCameraToBounds(
            camera as OrthographicCamera,
            controls,
            bounds,
            mode,
            viewportAspect
        );
        return;
    }

    const placement = computeCameraPlacement(bounds);
    const perspectiveCamera = camera as PerspectiveCamera;
    const aspect = Number.isFinite(viewportAspect) && viewportAspect > 0 ? viewportAspect : 1;
    const verticalHalfFov = (perspectiveCamera.fov * Math.PI) / 360;
    const horizontalHalfFov = Math.atan(Math.tan(verticalHalfFov) * aspect);
    const fittingHalfFov = Math.min(verticalHalfFov, horizontalHalfFov);
    const sphere = bounds.getBoundingSphere(new Sphere());
    const distance = (Math.max(sphere.radius, 1) / Math.tan(fittingHalfFov)) * 1.1;
    const direction = new Vector3(...placement.position)
        .sub(new Vector3(...placement.target))
        .normalize();
    const position = new Vector3(...placement.target).add(direction.multiplyScalar(distance));
    camera.position.copy(position);
    if (!controls) {
        camera.lookAt(...placement.target);
        return;
    }

    const wasDamping = controls.enableDamping;
    controls.enableDamping = false;
    controls.target.set(...placement.target);
    controls.update();
    controls.enableDamping = wasDamping;
}

function fitOrthographicCameraToBounds(
    camera: OrthographicCamera,
    controls: OrbitControls | undefined,
    bounds: Box3,
    mode: 'top' | 'side' | 'front',
    viewportAspect: number
): void {
    const center = bounds.getCenter(new Vector3());
    const size = bounds.getSize(new Vector3());
    const projectedWidth = mode === 'side' ? size.y : size.x;
    const projectedHeight = mode === 'top' ? size.y : size.z;
    const aspect = getValidAspect(viewportAspect);
    const projectedExtent = getProjectedExtent(projectedWidth, projectedHeight, aspect);
    const depthExtent = mode === 'top' ? size.z : mode === 'side' ? size.x : size.y;
    const distance = depthExtent / 2 + projectedExtent * 2;
    const { direction, up } = ORTHOGRAPHIC_VIEWS[mode];

    camera.left = -aspect;
    camera.right = aspect;
    camera.top = 1;
    camera.bottom = -1;
    camera.position.set(
        center.x + direction[0] * distance,
        center.y + direction[1] * distance,
        center.z + direction[2] * distance
    );
    camera.up.fromArray(up);
    camera.zoom = FITTED_ZOOM_SCALE / projectedExtent;
    camera.updateProjectionMatrix();
    if (!controls) {
        camera.lookAt(center.x, center.y, center.z);
        return;
    }

    controls.target.copy(center);
    controls.update();
}

/** Below this squared length, the view looks almost along the world up axis. */
const MIN_LEVEL_UP_LENGTH_SQ = 1e-6;

/**
 * Fits an object view to look straight at the faces of the selected cuboid. The screen up stays
 * level with the world, so that a selection does not roll the view.
 */
export function fitCameraToCuboid(
    camera: OrthographicCamera,
    controls: OrbitControls,
    cuboid: CuboidAnnotation,
    mode: 'top' | 'side' | 'front',
    aspect: number
): void {
    const halfSize = new Vector3(...cuboid.size).multiplyScalar(0.5);
    // The heading points along local +X: front looks along -X, side along +Y.
    const localMode = mode === 'front' ? 'side' : mode === 'side' ? 'front' : 'top';
    fitCameraToBounds(
        camera,
        undefined,
        new Box3(halfSize.clone().negate(), halfSize),
        localMode,
        aspect
    );
    const rotation = new Quaternion(...cuboid.rotation);
    const center = new Vector3(...cuboid.center);
    camera.position.applyQuaternion(rotation).add(center);
    levelCameraUp(camera, center, mode, camera.up.applyQuaternion(rotation));
    updateWithoutDamping(controls, center);
    // The level screen up can turn the cuboid on screen, so the zoom of the local fit can clip it.
    zoomToFitCuboid(camera, cuboid, getValidAspect(aspect));
}

/** Sets the zoom so that the corners of `cuboid`, as the camera sees them, fit the viewport. */
function zoomToFitCuboid(
    camera: OrthographicCamera,
    cuboid: Pick<CuboidAnnotation, 'center' | 'size' | 'rotation'>,
    aspect: number
): void {
    camera.updateMatrixWorld();
    const rotation = new Quaternion(...cuboid.rotation);
    const center = new Vector3(...cuboid.center);
    const halfSize = new Vector3(...cuboid.size).multiplyScalar(0.5);
    let halfWidth = 0;
    let halfHeight = 0;
    for (const cornerSign of CUBE_CORNER_SIGNS) {
        const corner = cornerSign
            .clone()
            .multiply(halfSize)
            .applyQuaternion(rotation)
            .add(center)
            .applyMatrix4(camera.matrixWorldInverse);
        halfWidth = Math.max(halfWidth, Math.abs(corner.x));
        halfHeight = Math.max(halfHeight, Math.abs(corner.y));
    }
    const projectedWidth = halfWidth * 2;
    const projectedHeight = halfHeight * 2;
    camera.zoom = FITTED_ZOOM_SCALE / getProjectedExtent(projectedWidth, projectedHeight, aspect);
    camera.updateProjectionMatrix();
}

function getValidAspect(viewportAspect: number): number {
    return Number.isFinite(viewportAspect) && viewportAspect > 0 ? viewportAspect : 1;
}

/** Returns the extent that the view must show: at least the height, the width and 1 m. */
function getProjectedExtent(width: number, height: number, aspect: number): number {
    return Math.max(height, width / aspect, 1);
}

/**
 * Moves an object view rigidly with its edited cuboid, keeping zoom and pan offset. The screen up
 * stays level with the world.
 */
export function followCuboidWithCamera(
    camera: OrthographicCamera,
    controls: OrbitControls,
    mode: 'top' | 'side' | 'front',
    previous: Pick<CuboidAnnotation, 'center' | 'rotation'>,
    next: Pick<CuboidAnnotation, 'center' | 'rotation'>
): void {
    const previousCenter = new Vector3(...previous.center);
    const nextCenter = new Vector3(...next.center);
    const delta = new Quaternion(...next.rotation).multiply(
        new Quaternion(...previous.rotation).invert()
    );
    const follow = (point: Vector3) =>
        point.sub(previousCenter).applyQuaternion(delta).add(nextCenter);
    follow(camera.position);
    const target = follow(controls.target.clone());
    levelCameraUp(camera, target, mode, camera.up.applyQuaternion(delta));
    updateWithoutDamping(controls, target);
}

/**
 * Sets the camera up to the world up of the view, projected on the screen plane. When the view
 * looks almost along the world up axis, the camera uses `fallbackUp`.
 */
function levelCameraUp(
    camera: OrthographicCamera,
    target: Vector3,
    mode: 'top' | 'side' | 'front',
    fallbackUp: Vector3
): void {
    const viewDirection = target.clone().sub(camera.position).normalize();
    const levelUp = new Vector3(...ORTHOGRAPHIC_VIEWS[mode].up).projectOnPlane(viewDirection);
    const isDegenerate = levelUp.lengthSq() < MIN_LEVEL_UP_LENGTH_SQ;
    camera.up.copy(isDegenerate ? fallbackUp : levelUp).normalize();
}

function updateWithoutDamping(controls: OrbitControls, target: Vector3): void {
    const wasDamping = controls.enableDamping;
    controls.enableDamping = false;
    controls.target.copy(target);
    controls.update();
    controls.enableDamping = wasDamping;
}
