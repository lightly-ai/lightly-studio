import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import {
    GROUND_CLEARANCE,
    estimateGroundHeight,
    forEachPoint,
    type ScreenPoint
} from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
import type { ProjectedPoints } from './projectionCache';

/** Depth in metres behind the nearest point under the brush that the brush still takes. */
export const DEPTH_BAND = 2;
/** Radius in metres around the nearest point under the brush that is searched for the ground. */
export const SPRAY_GROUND_SEARCH_RADIUS = 4;

const FLOATS_PER_POINT = 3;

export interface BrushSample {
    center: ScreenPoint;
    radiusPx: number;
    groundZ: number | null;
}

type BrushPointVisitor = (index: number, x: number, y: number, z: number, depth: number) => void;

/** Indices of the points under the brush that are above the ground and within DEPTH_BAND of the nearest such point. */
export function selectPointsUnderBrush(
    points: PointBatch,
    projected: ProjectedPoints,
    sample: BrushSample
): number[] {
    const { center, radiusPx, groundZ } = sample;
    const candidates: number[] = [];
    let nearestDepth = Infinity;
    forEachPointUnderBrush(points, projected, center, radiusPx, (index, _x, _y, z, depth) => {
        if (groundZ !== null && z <= groundZ + GROUND_CLEARANCE) return;
        candidates.push(index);
        nearestDepth = Math.min(nearestDepth, depth);
    });
    const farthestDepth = nearestDepth + DEPTH_BAND;
    return candidates.filter(
        (index) => projected.screen[index * FLOATS_PER_POINT + 2] <= farthestDepth
    );
}

/** Ground height around the nearest point under the brush; undefined when no point is under it, null when no ground is found. */
export function estimateStrokeGround(
    points: PointBatch,
    projected: ProjectedPoints,
    center: ScreenPoint,
    radiusPx: number
): number | null | undefined {
    let nearest: { x: number; y: number } | undefined;
    let nearestDepth = Infinity;
    forEachPointUnderBrush(points, projected, center, radiusPx, (_index, x, y, _z, depth) => {
        if (depth >= nearestDepth) return;
        nearestDepth = depth;
        nearest = { x, y };
    });
    if (!nearest) return undefined;
    return estimateGroundHeight(points, nearest.x, nearest.y, SPRAY_GROUND_SEARCH_RADIUS);
}

/** Calls the visitor for each point in front of the camera whose screen position is within the radius. */
function forEachPointUnderBrush(
    points: PointBatch,
    projected: ProjectedPoints,
    center: ScreenPoint,
    radiusPx: number,
    visit: BrushPointVisitor
): void {
    const { screen } = projected;
    const radiusSquared = radiusPx ** 2;
    let index = 0;
    forEachPoint(points, (x, y, z) => {
        const offset = index * FLOATS_PER_POINT;
        const offsetX = screen[offset] - center.x;
        const offsetY = screen[offset + 1] - center.y;
        // A NaN offset, from a point behind the camera, fails this test.
        if (offsetX ** 2 + offsetY ** 2 <= radiusSquared) {
            visit(index, x, y, z, screen[offset + 2]);
        }
        index++;
    });
}
