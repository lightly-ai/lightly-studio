import { drag, type DragBehavior } from 'd3-drag';
import type { PolygonEditKind } from '#lib/hooks/index.ts';
import {
    clampPoint,
    insertVertex,
    moveVertex,
    projectOntoSegment,
    translateParts,
    type ImageBounds,
    type PolygonParts,
    type PolygonPoint
} from '#lib/utils/index.ts';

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
    /** "mouse", or the identifier of the touch. */
    identifier: 'mouse' | number;
    sourceEvent: MouseEvent | TouchEvent;
}

interface DragGesture {
    /** Returns the parts for the pointer position, computed from the parts at the drag start. */
    computeParts: (startParts: PolygonParts, event: PolygonDragEvent) => PolygonParts;
    edit: PolygonEditKind;
    /** Runs at the end instead of onCommit when the pointer never left its start. */
    onClick?: (startParts: PolygonParts, startEvent: PolygonDragEvent) => void;
    /** Pointer movement in screen pixels that the gesture ignores until the pointer goes farther. */
    ignoredDistancePx: number;
    callbacks: PolygonDragCallbacks;
}

const createEditDrag = <HandleElement extends SVGElement>({
    computeParts,
    edit,
    onClick,
    ignoredDistancePx,
    callbacks
}: DragGesture): DragBehavior<HandleElement, unknown, unknown> => {
    // One gesture at a time: a second touch would start from the first touch's preview.
    let activeGesture: PolygonDragEvent['identifier'] | null = null;
    let startParts: PolygonParts;
    let startEvent: PolygonDragEvent;
    let latestParts: PolygonParts | null = null;
    let startPosition: ScreenPosition;
    let hasLeftStart = false;

    const finish = () => {
        if (latestParts && !arePartsEqual(startParts, latestParts)) {
            callbacks.onCommit(startParts, latestParts, edit);
        } else if (!hasLeftStart) {
            onClick?.(startParts, startEvent);
        }
    };

    return drag<HandleElement, unknown>()
        .on('start', (event: PolygonDragEvent) => {
            if (activeGesture !== null) return;
            activeGesture = event.identifier;
            startParts = callbacks.getParts();
            startEvent = event;
            latestParts = null;
            startPosition = getScreenPosition(event);
            hasLeftStart = false;
            callbacks.onStart();
        })
        .on('drag', (event: PolygonDragEvent) => {
            if (event.identifier !== activeGesture) return;
            const distance = getScreenDistance(startPosition, getScreenPosition(event));
            hasLeftStart ||= distance > ignoredDistancePx;
            if (!hasLeftStart) return;
            latestParts = computeParts(startParts, event);
            callbacks.onPreview(latestParts);
        })
        .on('end', (event: PolygonDragEvent) => {
            if (event.identifier !== activeGesture) return;
            activeGesture = null;
            try {
                finish();
            } finally {
                callbacks.onEnd();
            }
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

/**
 * Inserts the vertex on the first move, then moves it. A click inserts it at the split point, the
 * pointer projected onto the edge. Commits 'insert_vertex'.
 */
export const createSplitDrag = (
    callbacks: PolygonDragCallbacks,
    partIndex: number,
    edgeStartIndex: number
): DragBehavior<SVGLineElement, unknown, unknown> => {
    const insertAt = (startParts: PolygonParts, point: PolygonPoint) =>
        insertVertex(startParts, partIndex, edgeStartIndex, clampPoint(point, callbacks.bounds));
    const getSplitPoint = (startParts: PolygonParts, event: PolygonDragEvent) => {
        const part = startParts[partIndex];
        const edgeEnd = part[(edgeStartIndex + 1) % part.length];
        return projectOntoSegment(part[edgeStartIndex], edgeEnd, toPoint(event));
    };
    return createEditDrag<SVGLineElement>({
        callbacks,
        edit: 'insert_vertex',
        ignoredDistancePx: 0,
        computeParts: (startParts, event) => insertAt(startParts, toPoint(event)),
        onClick: (startParts, startEvent) =>
            callbacks.onCommit(
                startParts,
                insertAt(startParts, getSplitPoint(startParts, startEvent)),
                'insert_vertex'
            )
    });
};

/** Moves the part, or all parts when partIndex is null. A drag that stays within CLICK_DISTANCE_PX calls onClick instead. */
export const createFillDrag = (
    callbacks: PolygonDragCallbacks & { onClick: () => void },
    partIndex: number | null
): DragBehavior<SVGPathElement, unknown, unknown> =>
    createEditDrag<SVGPathElement>({
        callbacks,
        edit: partIndex === null ? 'move_polygon' : 'move_part',
        onClick: callbacks.onClick,
        ignoredDistancePx: CLICK_DISTANCE_PX,
        computeParts: (startParts, event) =>
            translateParts(startParts, partIndex, getDragOffset(event), callbacks.bounds)
    });

const toPoint = (event: PolygonDragEvent): PolygonPoint => [event.x, event.y];

const getDragOffset = (event: PolygonDragEvent): PolygonPoint => [
    event.x - event.subject.x,
    event.y - event.subject.y
];

// A touch event has no client position of its own: it lists the touches that changed.
const getScreenPosition = ({ sourceEvent, identifier }: PolygonDragEvent): ScreenPosition => {
    if (!('changedTouches' in sourceEvent)) return sourceEvent;
    const touch = Array.from(sourceEvent.changedTouches).find(
        (changed) => changed.identifier === identifier
    );
    if (touch === undefined) throw new Error(`The event does not list touch ${identifier}.`);
    return touch;
};

const getScreenDistance = (start: ScreenPosition, end: ScreenPosition): number =>
    Math.hypot(end.clientX - start.clientX, end.clientY - start.clientY);

const arePartsEqual = (first: PolygonParts, second: PolygonParts): boolean =>
    JSON.stringify(first) === JSON.stringify(second);
