import type { Object3D } from 'three';
import type * as Domain from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';
import type { useUpdateCuboidAnnotation } from '#lib/components/PointCloudLabelingWorkspace/useUpdateCuboidAnnotation/index.ts';
import { MIN_CUBOID_SIZE } from './CuboidFaceResize/cuboidFaceResize';

export function captureTransformSnapshot(obj: Object3D) {
    return {
        position: obj.position.clone(),
        quaternion: obj.quaternion.clone(),
        scale: obj.scale.clone()
    };
}

export function restoreTransformSnapshot(
    obj: Object3D,
    snapshot: ReturnType<typeof captureTransformSnapshot>
): void {
    obj.position.copy(snapshot.position);
    obj.quaternion.copy(snapshot.quaternion);
    obj.scale.copy(snapshot.scale);
}

const EDIT_MODES = ['translate', 'rotate', 'resize'] as const;

/**
 * Returns the edit handles to show on a selected cuboid. Every view shows all handles, so a
 * selected cuboid is editable without a tool change. A locked cuboid has no handles.
 */
export function getCuboidEditModes({
    tool,
    isEditingMode,
    isLocked
}: {
    tool: Domain.WorkspaceTool;
    isEditingMode: boolean;
    isLocked: boolean;
}): (typeof EDIT_MODES)[number][] {
    const isDrawingTool = tool === 'create-cuboid' || tool === 'spray-cuboid';
    if (!isEditingMode || isLocked || isDrawingTool) return [];
    return [...EDIT_MODES];
}

/**
 * Returns the axes of a gizmo. Rotation is limited to one axis: the yaw in perspective, and the
 * world axis perpendicular to the view in orthographic views.
 */
export function getCuboidGizmoOptions(mode: string, cameraMode: Domain.CameraMode) {
    if (mode !== 'rotate')
        return { space: 'local' as const, showX: true, showY: true, showZ: true };
    if (cameraMode === 'perspective')
        return { space: 'local' as const, showX: false, showY: false, showZ: true };
    return {
        space: 'world' as const,
        showX: cameraMode === 'side',
        showY: cameraMode === 'front',
        showZ: cameraMode === 'top'
    };
}

type CuboidTransformPayload = Parameters<
    ReturnType<typeof useUpdateCuboidAnnotation>['handleCuboidTransform']
>[0];

/**
 * Reads the current transform of `obj`, resets its scale to (1,1,1), and returns
 * the cuboid geometry payload ready for `handleCuboidTransform`.
 *
 * @param annotation - The annotation whose geometry is being updated.
 * @param obj - The Three.js object after the gizmo has mutated it.
 * @param currentSize - Optional working size to use instead of annotation.size.
 *   Pass the size from a previous resize so successive drags accumulate correctly
 *   before the refreshed annotation data arrives.
 * @returns The new geometry expressed in the annotation-update domain type.
 */
export function buildCuboidTransformPayload(
    annotation: Domain.CuboidAnnotation,
    obj: Object3D,
    currentSize?: Domain.Vector3
): CuboidTransformPayload {
    const center: Domain.Vector3 = [obj.position.x, obj.position.y, obj.position.z];
    const q = obj.quaternion;
    const rotation: Domain.Quaternion = [q.x, q.y, q.z, q.w];
    const baseSize = currentSize ?? annotation.size;
    const size: Domain.Vector3 = [
        Math.max(baseSize[0] * obj.scale.x, MIN_CUBOID_SIZE),
        Math.max(baseSize[1] * obj.scale.y, MIN_CUBOID_SIZE),
        Math.max(baseSize[2] * obj.scale.z, MIN_CUBOID_SIZE)
    ];
    obj.scale.set(1, 1, 1);
    return { annotationId: annotation.id, frameId: annotation.frameId, center, rotation, size };
}
