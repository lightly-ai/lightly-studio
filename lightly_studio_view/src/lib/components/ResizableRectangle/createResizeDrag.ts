import type { BoundingBox } from '#lib/types.ts';
import { drag } from 'd3-drag';

const MIN_SIZE = 1;

/** The edge of a span that a resize handle moves. */
type SpanEdge = 'start' | 'end';

/** A 1D interval of the box, horizontal or vertical. */
interface Span {
    start: number;
    size: number;
}

export function createResizeDrag({
    handle,
    getCurrentBbox,
    onResize,
    onDragEnd,
    onInteractionStart,
    onInteractionEnd
}: {
    handle: string;
    getCurrentBbox: () => BoundingBox;
    onResize?: (newBbox: BoundingBox) => void;
    onDragEnd?: (newBbox: BoundingBox) => void;
    onInteractionStart?: () => void;
    onInteractionEnd?: () => void;
}) {
    let dragStartBbox: BoundingBox;

    return drag()
        .on('start', () => {
            // Capture the current bbox when drag starts
            dragStartBbox = getCurrentBbox();
            onInteractionStart?.();
        })
        .on('drag', (event) => {
            const totalDx = event.x - event.subject.x;
            const totalDy = event.y - event.subject.y;
            onResize?.(resizeBbox(dragStartBbox, handle, totalDx, totalDy));
        })
        .on('end', () => {
            const { x, y, width, height } = getCurrentBbox();
            const bboxChanged =
                x !== dragStartBbox.x ||
                y !== dragStartBbox.y ||
                width !== dragStartBbox.width ||
                height !== dragStartBbox.height;
            if (onDragEnd && bboxChanged) {
                onDragEnd({ x, y, width, height });
            }
            onInteractionEnd?.();
        });
}

function resizeBbox(
    startBbox: BoundingBox,
    handle: string,
    totalDx: number,
    totalDy: number
): BoundingBox {
    const horizontal = resizeSpan(
        { start: startBbox.x, size: startBbox.width },
        totalDx,
        getSpanEdge(handle, 'w', 'e')
    );
    const vertical = resizeSpan(
        { start: startBbox.y, size: startBbox.height },
        totalDy,
        getSpanEdge(handle, 'n', 's')
    );
    return {
        x: Math.round(horizontal.start),
        y: Math.round(vertical.start),
        width: Math.round(horizontal.size),
        height: Math.round(vertical.size)
    };
}

function getSpanEdge(handle: string, startSide: string, endSide: string): SpanEdge | undefined {
    if (handle.includes(startSide)) return 'start';
    if (handle.includes(endSide)) return 'end';
    return undefined;
}

function resizeSpan(span: Span, delta: number, edge: SpanEdge | undefined): Span {
    if (edge === 'start') return resizeSpanStart(span, delta);
    const size = edge === 'end' ? span.size + delta : span.size;
    return { start: span.start, size: Math.max(size, MIN_SIZE) };
}

function resizeSpanStart(span: Span, delta: number): Span {
    const size = span.size - delta;
    if (size >= MIN_SIZE) return { start: span.start + delta, size };
    // Keep the end edge fixed, so that the box does not jump.
    return { start: span.start + span.size - MIN_SIZE, size: MIN_SIZE };
}
