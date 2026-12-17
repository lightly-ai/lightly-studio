import { OrthographicCamera, PerspectiveCamera, Vector3 } from 'three';

const MAX_SAME_TARGET_DISTANCE_SQUARED = 1e-12;
const MAX_SAME_RATIO_ERROR = 1e-8;

/** Camera-independent target and scale used to synchronize scene viewports. */
export interface SceneViewState {
    /** Shared world-space point around which the cameras pan and zoom. */
    target: readonly [number, number, number];
    /** World units per CSS pixel at the shared camera target. */
    worldUnitsPerPixel: number;
}

/** Drawable viewport dimensions, excluding device pixel ratio. */
interface ViewportSize {
    /** Viewport width in CSS pixels. */
    width: number;
    /** Viewport height in CSS pixels. */
    height: number;
}

/** Measures scene scale without changing annotation or point-cloud geometry. */
export function getCameraWorldUnitsPerPixel(
    camera: PerspectiveCamera | OrthographicCamera,
    target: Vector3,
    viewportHeight: number
): number | undefined {
    if (viewportHeight <= 0) return undefined;
    const visibleHeight =
        camera instanceof OrthographicCamera
            ? (camera.top - camera.bottom) / camera.zoom
            : 2 *
              camera.position.distanceTo(target) *
              Math.tan((camera.getEffectiveFOV() * Math.PI) / 360);
    const scale = visibleHeight / viewportHeight;
    return Number.isFinite(scale) && scale > 0 ? scale : undefined;
}

/** Applies shared scene scale after zooming, panning, or resizing a viewport. */
export function applyCameraViewState(
    camera: PerspectiveCamera | OrthographicCamera,
    target: Vector3,
    state: SceneViewState,
    viewport: ViewportSize
): boolean {
    if (!isDrawable(viewport) || !isValidScale(state.worldUnitsPerPixel)) return false;
    const nextTarget = new Vector3(...state.target);
    if (isCameraAtViewState(camera, target, nextTarget, state.worldUnitsPerPixel, viewport)) {
        return false;
    }
    camera.position.add(nextTarget.clone().sub(target));
    target.copy(nextTarget);
    const visibleHeight = state.worldUnitsPerPixel * viewport.height;
    if (camera instanceof OrthographicCamera) {
        setOrthographicView(camera, visibleHeight, viewport);
    } else {
        setPerspectiveView(camera, target, visibleHeight, viewport);
    }
    camera.updateProjectionMatrix();
    return true;
}

function isDrawable({ width, height }: ViewportSize): boolean {
    return width > 0 && height > 0;
}

function isValidScale(worldUnitsPerPixel: number): boolean {
    return Number.isFinite(worldUnitsPerPixel) && worldUnitsPerPixel > 0;
}

function isCameraAtViewState(
    camera: PerspectiveCamera | OrthographicCamera,
    target: Vector3,
    nextTarget: Vector3,
    worldUnitsPerPixel: number,
    { width, height }: ViewportSize
): boolean {
    const currentScale = getCameraWorldUnitsPerPixel(camera, target, height);
    if (currentScale === undefined) return false;
    const isSameTarget = target.distanceToSquared(nextTarget) < MAX_SAME_TARGET_DISTANCE_SQUARED;
    const isSameScale = Math.abs(currentScale / worldUnitsPerPixel - 1) < MAX_SAME_RATIO_ERROR;
    const isSameAspect = Math.abs(getCameraAspect(camera) - width / height) < MAX_SAME_RATIO_ERROR;
    return isSameTarget && isSameScale && isSameAspect;
}

function getCameraAspect(camera: PerspectiveCamera | OrthographicCamera): number {
    if (camera instanceof OrthographicCamera) {
        return (camera.right - camera.left) / (camera.top - camera.bottom);
    }
    return camera.aspect;
}

function setOrthographicView(
    camera: OrthographicCamera,
    visibleHeight: number,
    { width, height }: ViewportSize
): void {
    camera.top = 1;
    camera.bottom = -1;
    camera.left = -width / height;
    camera.right = width / height;
    camera.zoom = 2 / visibleHeight;
}

function setPerspectiveView(
    camera: PerspectiveCamera,
    target: Vector3,
    visibleHeight: number,
    { width, height }: ViewportSize
): void {
    const distance = visibleHeight / (2 * Math.tan((camera.getEffectiveFOV() * Math.PI) / 360));
    const direction = camera.position.clone().sub(target);
    if (direction.lengthSq() === 0) camera.getWorldDirection(direction).negate();
    camera.position.copy(target).add(direction.normalize().multiplyScalar(distance));
    camera.aspect = width / height;
}
