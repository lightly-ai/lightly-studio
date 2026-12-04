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

interface PolygonDragEvent {
    x: number;
    y: number;
    subject: { x: number; y: number };
}

interface DragGesture {
    /** Returns the parts for the pointer position, computed from the parts at the drag start. */
    computeParts: (startParts: PolygonParts, event: PolygonDragEvent) => PolygonParts;
    edit: PolygonEditKind;
    /** Runs at the end instead of onCommit when nothing changed. */
    onUnchanged?: () => void;
    callbacks: PolygonDragCallbacks;
}

const createEditDrag = <HandleElement extends SVGElement>({
    computeParts,
    edit,
    onUnchanged,
    callbacks
}: DragGesture): DragBehavior<HandleElement, unknown, unknown> => {
    let startParts: PolygonParts;
    let latestParts: PolygonParts | null = null;

    return drag<HandleElement, unknown>()
        .on('start', () => {
            startParts = callbacks.getParts();
            latestParts = null;
            callbacks.onStart();
        })
        .on('drag', (event: PolygonDragEvent) => {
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
        computeParts: (startParts, event) =>
            insertVertex(
                startParts,
                partIndex,
                edgeStartIndex,
                clampPoint(toPoint(event), callbacks.bounds)
            )
    });

/** Moves the part, or all parts when partIndex is null. A drag without movement calls onClick instead. */
export const createFillDrag = (
    callbacks: PolygonDragCallbacks & { onClick: () => void },
    partIndex: number | null
): DragBehavior<SVGPathElement, unknown, unknown> =>
    createEditDrag<SVGPathElement>({
        callbacks,
        edit: partIndex === null ? 'move_polygon' : 'move_part',
        onUnchanged: callbacks.onClick,
        computeParts: (startParts, event) =>
            translateParts(
                startParts,
                partIndex,
                getDragOffset(event),
                callbacks.bounds
            )
    });

const toPoint = (event: PolygonDragEvent): PolygonPoint => [event.x, event.y];

const getDragOffset = (event: PolygonDragEvent): PolygonPoint => [
    event.x - event.subject.x,
    event.y - event.subject.y
];

const arePartsEqual = (first: PolygonParts, second: PolygonParts): boolean =>
    JSON.stringify(first) === JSON.stringify(second);
