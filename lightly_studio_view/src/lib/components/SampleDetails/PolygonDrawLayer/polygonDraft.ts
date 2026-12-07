import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { isPolygonAnnotation } from '$lib/services/types';
import { MIN_POLYGON_PART_VERTICES, type PolygonPoint } from '$lib/utils';
import type { PolygonDraft } from './usePolygonDraft';

/** Screen distance between two points added while tracing. */
export const TRACE_SPACING_PX = 12;
/** Screen radius around the first vertex that closes the polygon. */
export const CLOSE_RADIUS_PX = 8;
/** Screen radius of a vertex dot of the draft. */
export const DRAFT_VERTEX_RADIUS_PX = 4;

// Points are in image pixels, so the screen distance is the image distance times the zoom.
const screenDistance = (a: PolygonPoint, b: PolygonPoint, scale: number): number =>
    Math.hypot(a[0] - b[0], a[1] - b[1]) * scale;

export const shouldAddTracePoint = (
    last: PolygonPoint,
    point: PolygonPoint,
    scale: number
): boolean => screenDistance(last, point, scale) >= TRACE_SPACING_PX;

export const canClosePolygon = (vertices: PolygonPoint[]): boolean =>
    vertices.length >= MIN_POLYGON_PART_VERTICES;

export const isOnFirstVertex = (
    vertices: PolygonPoint[],
    point: PolygonPoint,
    scale: number
): boolean => vertices.length > 0 && screenDistance(vertices[0], point, scale) <= CLOSE_RADIUS_PX;

/** Whether a click at the point closes the polygon. */
export const isClosingClick = (
    vertices: PolygonPoint[],
    point: PolygonPoint,
    scale: number
): boolean => canClosePolygon(vertices) && isOnFirstVertex(vertices, point, scale);

/** A trace closes when it left the first vertex's radius and ends back in it. */
export const doesTraceClose = (
    trace: PolygonPoint[],
    vertices: PolygonPoint[],
    scale: number
): boolean => {
    const hasLeft = trace.some((point) => !isOnFirstVertex(vertices, point, scale));
    return hasLeft && isOnFirstVertex(vertices, trace[trace.length - 1], scale);
};

interface GetAddPartTargetParams {
    draft: PolygonDraft | null;
    isShiftHeld: boolean;
    selected: AnnotationView | undefined;
    isLocked: (annotationId: string) => boolean;
}

/**
 * The ID of the polygon that gets the drawn polygon as a new part. A draft keeps the target that
 * it started with. Before a draft, Shift makes the selected unlocked polygon the target.
 */
export const getAddPartTarget = ({
    draft,
    isShiftHeld,
    selected,
    isLocked
}: GetAddPartTargetParams): string | null => {
    if (draft) return draft.addPartTo;
    if (!isShiftHeld || !selected || !isPolygonAnnotation(selected)) return null;
    return isLocked(selected.sample_id) ? null : selected.sample_id;
};
