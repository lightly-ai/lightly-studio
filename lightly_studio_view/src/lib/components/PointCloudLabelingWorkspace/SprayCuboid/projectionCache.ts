import type { Camera } from 'three';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import {
    createScreenProjection,
    forEachPoint,
    type ViewportRect
} from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';

const FLOATS_PER_POINT = 3;

export interface ProjectedPoints {
    /** 3 floats per point: screen x, screen y, view depth. x is NaN for a point behind the camera. */
    readonly screen: Float32Array;
    readonly count: number;
}

interface CacheKey {
    points: PointBatch;
    projectionMatrix: number[];
    viewMatrix: number[];
    width: number;
    height: number;
}

/** Projects the points once and reuses the result until the points, camera or viewport size change. */
export function createProjectionCache() {
    let key: CacheKey | undefined;
    let projected: ProjectedPoints | undefined;

    return {
        get(points: PointBatch, camera: Camera, viewport: ViewportRect): ProjectedPoints {
            const nextKey = createKey(points, camera, viewport);
            if (projected && key && isSameKey(key, nextKey)) return projected;
            key = nextKey;
            projected = projectPoints(points, camera, viewport);
            return projected;
        }
    };
}

function createKey(points: PointBatch, camera: Camera, viewport: ViewportRect): CacheKey {
    return {
        points,
        projectionMatrix: [...camera.projectionMatrix.elements],
        viewMatrix: [...camera.matrixWorldInverse.elements],
        width: viewport.width,
        height: viewport.height
    };
}

function isSameKey(a: CacheKey, b: CacheKey): boolean {
    return (
        a.points === b.points &&
        a.width === b.width &&
        a.height === b.height &&
        a.projectionMatrix.every((value, index) => value === b.projectionMatrix[index]) &&
        a.viewMatrix.every((value, index) => value === b.viewMatrix[index])
    );
}

function projectPoints(
    points: PointBatch,
    camera: Camera,
    viewport: ViewportRect
): ProjectedPoints {
    const count = countPoints(points);
    const screen = new Float32Array(count * FLOATS_PER_POINT);
    const projection = createScreenProjection(camera, viewport);
    let offset = 0;
    forEachPoint(points, (x, y, z) => {
        if (!projection.project(x, y, z, screen, offset)) screen[offset] = NaN;
        offset += FLOATS_PER_POINT;
    });
    return { screen, count };
}

function countPoints(points: PointBatch): number {
    return (points.segments ?? [points]).reduce((total, segment) => total + segment.count, 0);
}
