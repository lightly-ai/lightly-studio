import { drag, type DragBehavior } from 'd3-drag';
import type { PolygonPoint } from '#lib/utils/index.ts';
import {
    doesTraceClose,
    isClosingClick,
    isOnFirstVertex,
    shouldAddTracePoint
} from './polygonDraft';

interface PolygonDrawDragParams {
    /** The vertices of the draft, null without a draft. */
    getVertices: () => PolygonPoint[] | null;
    getScale: () => number;
    /** false during a pan. */
    isEnabled: () => boolean;
    /** Converts the drag position to a point in the image. */
    toImagePoint: (position: [number, number]) => PolygonPoint;
    /** Gets whether Shift was held at the mouse down. */
    startDraft: (point: PolygonPoint, isShiftHeld: boolean) => void;
    addVertex: (point: PolygonPoint) => void;
    close: () => void;
    onMove: (point: PolygonPoint) => void;
}

interface DrawDragEvent {
    x: number;
    y: number;
    sourceEvent: MouseEvent;
}

/** A click places a vertex, a held drag traces vertices. Both can close the polygon. */
export const createPolygonDrawDrag = ({
    getVertices,
    getScale,
    isEnabled,
    toImagePoint,
    startDraft,
    addVertex,
    close,
    onMove
}: PolygonDrawDragParams): DragBehavior<SVGRectElement, unknown, unknown> => {
    // The pointer positions of the running drag from its start, so one move from the start back to
    // the first vertex closes. null when its click closed the polygon or a pan ended the trace.
    let trace: PolygonPoint[] | null = null;

    const onStart = (event: DrawDragEvent) => {
        const point = toImagePoint([event.x, event.y]);
        const vertices = getVertices();
        trace = null;
        if (vertices && isClosingClick(vertices, point, getScale())) {
            close();
            return;
        }
        if (vertices) addVertex(point);
        else startDraft(point, event.sourceEvent.shiftKey);
        trace = [point];
    };

    const onDrag = (event: DrawDragEvent) => {
        // A pan that starts during a trace ends the trace: the held button moves the image.
        if (!isEnabled()) trace = null;
        const vertices = getVertices();
        if (!trace || !vertices) return;
        const point = toImagePoint([event.x, event.y]);
        onMove(point);
        trace.push(point);
        const isSpaced = shouldAddTracePoint(vertices[vertices.length - 1], point, getScale());
        // A point on the first vertex is the end of a closing trace, not a new vertex.
        if (isSpaced && !isOnFirstVertex(vertices, point, getScale())) addVertex(point);
    };

    const onEnd = () => {
        const vertices = getVertices();
        if (!isEnabled()) trace = null;
        if (trace && vertices && doesTraceClose(trace, vertices, getScale())) close();
        trace = null;
    };

    return drag<SVGRectElement, unknown>()
        .filter((event: MouseEvent) => isEnabled() && !event.ctrlKey && !event.button)
        .on('start', onStart)
        .on('drag', onDrag)
        .on('end', onEnd);
};
