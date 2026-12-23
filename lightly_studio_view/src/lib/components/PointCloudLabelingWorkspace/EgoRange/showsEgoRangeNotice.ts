import type { CameraMode } from '../domain';

/**
 * Shows the notice once, in the 3D view. An expanded Top view hides the 3D view, so the notice
 * moves to the Top view.
 */
export function showsEgoRangeNotice(
    cameraMode: CameraMode,
    expandedProjection: CameraMode | null
): boolean {
    if (cameraMode === 'perspective') return true;
    return cameraMode === 'top' && expandedProjection === 'top';
}
