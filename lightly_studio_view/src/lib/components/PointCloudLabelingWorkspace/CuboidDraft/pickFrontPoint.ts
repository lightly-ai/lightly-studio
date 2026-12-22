import type { Camera } from 'three';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import type { Vector3 } from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';
import type { ScreenPoint } from './cuboidDraft';
import { forEachPoint } from './forEachPoint';
import { createScreenProjection, type ViewportRect } from './screenProjection';

/** Pick radii in pixels; the larger ones reach the ground between lidar rings. */
export const PICK_RADII_PX = [6, 12, 24, 48] as const;
const MAX_PICK_RADIUS_PX = PICK_RADII_PX[PICK_RADII_PX.length - 1];

/**
 * Point from the smallest pick radius that contains one, or null. The first radius gives the
 * point nearest to the camera; a larger one gives the lowest point, usually the ground in a gap.
 */
export function pickFrontPoint(
    batch: PointBatch | undefined,
    camera: Camera,
    viewport: ViewportRect,
    pointer: ScreenPoint
): Vector3 | null {
    const pointerXPx = pointer.x - viewport.left;
    const pointerYPx = pointer.y - viewport.top;
    const projection = createScreenProjection(camera, viewport, {
        minXPx: pointerXPx - MAX_PICK_RADIUS_PX,
        maxXPx: pointerXPx + MAX_PICK_RADIUS_PX
    });
    const projected = new Float32Array(3);
    const picks: (Vector3 | null)[] = PICK_RADII_PX.map(() => null);
    const pickScores: number[] = PICK_RADII_PX.map(() => Infinity);
    forEachPoint(batch, (x, y, z) => {
        if (!projection.project(x, y, z, projected, 0)) return;
        const offsetXPx = projected[0] - pointerXPx;
        const offsetYPx = projected[1] - pointerYPx;
        const distanceSquared = offsetXPx ** 2 + offsetYPx ** 2;
        const ring = PICK_RADII_PX.findIndex((radius) => distanceSquared <= radius ** 2);
        if (ring < 0) return;
        const score = ring === 0 ? projected[2] : z;
        if (score >= pickScores[ring]) return;
        picks[ring] = [x, y, z];
        pickScores[ring] = score;
    });
    return picks.find((pick) => pick !== null) ?? null;
}
