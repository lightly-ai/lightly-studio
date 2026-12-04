import { drag, type DragBehavior } from 'd3-drag';
import type { PolygonEditKind } from '$lib/hooks';
import {
    clampPoint,
    insertVertex,
    moveVertex,
    translateParts,
    type ImageBounds,
    type PolygonParts,
    type PolygonPoint
} from '$lib/utils';

export interface PolygonDragCallbacks {
    getParts: () => PolygonParts;
    bounds: ImageBounds;
    /** Sets isMovingAnnotation. */
    onStart: () => void;
    onPreview: (parts: PolygonParts) => void;
    /** `previous` is the `getParts()` result from the drag start, never the preview. Only when the parts changed. */
    onCommit: (previous: PolygonParts, next: PolygonParts, edit: PolygonEditKind) => void;
    /** Always runs, after onCommit. */
    onEnd: () => void;
}

// A fill drag that stays closer than this to its start is a click. Screen pixels.
const CLICK_DISTANCE_PX = 3;

interface ScreenPosition {
    clientX: number;
    clientY: number;
}

interface PolygonDragEvent {
    x: number;
    y: number;
    subject: { x: number; y: number };
    sourceEvent: ScreenPosition;
}

interface DragGesture {
    /** Returns the parts for the pointer position, computed from the parts at the drag start. */
    computeParts: (startParts: PolygonParts, event: PolygonDragEvent) => PolygonParts;
    edit: PolygonEditKind;
    /** Runs at the end instead of onCommit when nothing changed. */
    onUnchanged?: () => void;
    /** Pointer movement in screen pixels that the gesture ignores until the pointer goes farther. */
    ignoredDistancePx: number;
    callbacks: PolygonDragCallbacks;
}

const createEditDrag = <HandleElement extends SVGElement>({
    computeParts,
    edit,
    onUnchanged,
    ignoredDistancePx,
    callbacks
}: DragGesture): DragBehavior<HandleElement, unknown, unknown> => {
    let startParts: PolygonParts;
    let latestParts: PolygonParts | null = null;
    let startPosition: ScreenPosition;
    let hasLeftStart = false;

    return drag<HandleElement, unknown>()
        .on('start', (event: PolygonDragEvent) => {
            startParts = callbacks.getParts();
            latestParts = null;
            startPosition = event.sourceEvent;
            hasLeftStart = false;
            callbacks.onStart();
        })
        .on('drag', (event: PolygonDragEvent) => {
            const distance = getScreenDistance(startPosition, event.sourceEvent);
            // A touch event has no client coordinates: its NaN distance counts as a move.
            const isWithinIgnoredDistance = distance <= ignoredDistancePx;
            hasLeftStart ||= !isWithinIgnoredDistance;
            if (!hasLeftStart) return;
            latestParts = computeParts(startParts, event);
            callbacks.onPreview(latestParts);
        })
        .on('end', () => {
            if (latestParts && !arePartsEqual(startParts, latestParts)) {
                callbacks.onCommit(startParts, latestParts, edit);
            } else {
                onUnchanged?.();
            }
            callbacks.onEnd();
        });
};

export const createVertexDrag = (
    callbacks: PolygonDragCallbacks,
    partIndex: number,
    vertexIndex: number
): DragBehavior<SVGCircleElement, unknown, unknown> =>
    createEditDrag<SVGCircleElement>({
        callbacks,
        edit: 'move_vertex',
        ignoredDistancePx: 0,
        // The offset, not the pointer: a vertex grabbed off its centre must not jump.
        computeParts: (startParts, event) => {
            const [startX, startY] = startParts[partIndex][vertexIndex];
            const [dx, dy] = getDragOffset(event);
            const point = clampPoint([startX + dx, startY + dy], callbacks.bounds);
            return moveVertex(startParts, partIndex, vertexIndex, point);
        }
    });

/** Inserts the vertex on the first move, then moves it. Commits 'insert_vertex'. */
export const createSplitDrag = (
    callbacks: PolygonDragCallbacks,
    partIndex: number,
    edgeStartIndex: number
): DragBehavior<SVGCircleElement, unknown, unknown> =>
    createEditDrag<SVGCircleElement>({
        callbacks,
        edit: 'insert_vertex',
        ignoredDistancePx: 0,
        computeParts: (startParts, event) =>
            insertVertex(
                startParts,
                partIndex,
                edgeStartIndex,
                clampPoint(toPoint(event), callbacks.bounds)
            )
    });

/** Moves the part, or all parts when partIndex is null. A drag that stays within CLICK_DISTANCE_PX calls onClick instead. */
export const createFillDrag = (
    callbacks: PolygonDragCallbacks & { onClick: () => void },
    partIndex: number | null
): DragBehavior<SVGPathElement, unknown, unknown> =>
    createEditDrag<SVGPathElement>({
        callbacks,
        edit: partIndex === null ? 'move_polygon' : 'move_part',
        onUnchanged: callbacks.onClick,
        ignoredDistancePx: CLICK_DISTANCE_PX,
        computeParts: (startParts, event) =>
            translateParts(startParts, partIndex, getDragOffset(event), callbacks.bounds)
    });

const toPoint = (event: PolygonDragEvent): PolygonPoint => [event.x, event.y];

const getDragOffset = (event: PolygonDragEvent): PolygonPoint => [
    event.x - event.subject.x,
    event.y - event.subject.y
];

const getScreenDistance = (start: ScreenPosition, end: ScreenPosition): number =>
    Math.hypot(end.clientX - start.clientX, end.clientY - start.clientY);

const arePartsEqual = (first: PolygonParts, second: PolygonParts): boolean =>
    JSON.stringify(first) === JSON.stringify(second);
