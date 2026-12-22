import { Quaternion, Vector3, type Camera } from 'three';
import type { SelectionFitView } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';

/** Shortest ground-plane length of the forward direction that gives a heading. */
const MIN_GROUND_DIRECTION = 1e-3;

/** View heading and position of the camera: forward direction on the ground, or screen-up for a camera looking straight down. */
export function getSprayView(camera: Camera): SelectionFitView {
    const forward = camera.getWorldDirection(new Vector3());
    const isLookingStraightDown = Math.hypot(forward.x, forward.y) < MIN_GROUND_DIRECTION;
    const direction = isLookingStraightDown ? getScreenUp(camera) : forward;
    const position = camera.getWorldPosition(new Vector3());
    return { yaw: Math.atan2(direction.y, direction.x), origin: [position.x, position.y] };
}

function getScreenUp(camera: Camera): Vector3 {
    return new Vector3(0, 1, 0).applyQuaternion(camera.getWorldQuaternion(new Quaternion()));
}
