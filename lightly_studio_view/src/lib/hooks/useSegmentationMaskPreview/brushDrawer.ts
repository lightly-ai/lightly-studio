import { getBrushAnchor, getStrokeSpans, type BrushSpan } from './brushFootprint';
import type { DrawBrushDotParams, DrawBrushLineParams, EnsureSourceMaskContext } from './types';

interface CreateBrushDrawerParams {
    ensureSourceMaskContext: EnsureSourceMaskContext;
    ensureStrokeMaskContext: EnsureSourceMaskContext;
}

export interface BrushDrawer {
    drawBrushDot: (params: DrawBrushDotParams) => void;
    drawBrushLine: (params: DrawBrushLineParams) => void;
}

// Brush strokes are filled as whole-pixel rects, so the mask gets no antialiased edges.
export function createBrushDrawer({
    ensureSourceMaskContext,
    ensureStrokeMaskContext
}: CreateBrushDrawerParams): BrushDrawer {
    const drawBrushDot = ({
        point,
        brushSize,
        width,
        height,
        compositeOperation = 'source-over'
    }: DrawBrushDotParams) => {
        const context = ensureSourceMaskContext(width, height);
        if (!context) return;

        const anchor = getBrushAnchor(point, brushSize);
        fillSpans({
            context,
            strokeContext: ensureStrokeMaskContext(width, height),
            compositeOperation,
            spans: getStrokeSpans({ from: anchor, to: anchor, size: brushSize, width, height })
        });
    };

    const drawBrushLine = ({
        from,
        to,
        brushSize,
        width,
        height,
        compositeOperation = 'source-over'
    }: DrawBrushLineParams) => {
        const context = ensureSourceMaskContext(width, height);
        if (!context) return;

        const spans = getStrokeSpans({
            from: getBrushAnchor(from, brushSize),
            to: getBrushAnchor(to, brushSize),
            size: brushSize,
            width,
            height
        });
        fillSpans({
            context,
            strokeContext: ensureStrokeMaskContext(width, height),
            compositeOperation,
            spans
        });
    };

    return {
        drawBrushDot,
        drawBrushLine
    };
}

function prepareContext(
    context: CanvasRenderingContext2D,
    compositeOperation: GlobalCompositeOperation
) {
    context.globalCompositeOperation = compositeOperation;
    context.fillStyle = 'black';
}

interface FillSpansParams {
    context: CanvasRenderingContext2D;
    strokeContext: CanvasRenderingContext2D | null;
    compositeOperation: GlobalCompositeOperation;
    spans: BrushSpan[];
}

// The stroke canvas always paints, so it keeps the stroke's own pixels even when the preview erases.
function fillSpans({ context, strokeContext, compositeOperation, spans }: FillSpansParams) {
    prepareContext(context, compositeOperation);
    if (strokeContext) prepareContext(strokeContext, 'source-over');
    for (const span of spans) {
        context.fillRect(span.xStart, span.y, span.width, 1);
        strokeContext?.fillRect(span.xStart, span.y, span.width, 1);
    }
}
