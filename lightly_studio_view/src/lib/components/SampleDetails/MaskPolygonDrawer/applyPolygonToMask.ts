import type { PolygonPoint } from '#lib/utils/index.ts';

interface ApplyPolygonToMaskParams {
    /** Binary mask in row-major order, `width * height` values of 0 or 1. */
    mask: Uint8Array;
    /** Vertices in image pixels. */
    vertices: PolygonPoint[];
    width: number;
    height: number;
}

// Pixels are sampled at their centers, as the brush footprint does.
const PIXEL_CENTER_OFFSET = 0.5;

/**
 * Returns a copy of the mask with each pixel whose center is inside the polygon set to 1.
 * Uses the even-odd rule, so a self-intersecting polygon leaves holes where it crosses itself.
 * The fill has no antialiasing, so the mask edge is the same as the polygon edge.
 */
export const applyPolygonToMask = ({
    mask,
    vertices,
    width,
    height
}: ApplyPolygonToMaskParams): Uint8Array => {
    const result = new Uint8Array(mask);
    const ys = vertices.map(([, y]) => y);
    const firstRow = Math.max(0, Math.floor(Math.min(...ys)));
    const lastRow = Math.min(height - 1, Math.ceil(Math.max(...ys)));

    for (let row = firstRow; row <= lastRow; row++) {
        const crossings = getRowCrossings(vertices, row + PIXEL_CENTER_OFFSET);
        for (let i = 0; i + 1 < crossings.length; i += 2) {
            const start = Math.max(0, Math.ceil(crossings[i] - PIXEL_CENTER_OFFSET));
            const end = Math.min(width, Math.ceil(crossings[i + 1] - PIXEL_CENTER_OFFSET));
            result.fill(1, row * width + start, row * width + Math.max(start, end));
        }
    }
    return result;
};

/**
 * The sorted x positions where the polygon edges cross the horizontal line at `y`. An edge
 * counts when `y` is in `[top, bottom)`, so a vertex on the line is counted once.
 */
function getRowCrossings(vertices: PolygonPoint[], y: number): number[] {
    const crossings: number[] = [];
    vertices.forEach(([x0, y0], index) => {
        const [x1, y1] = vertices[(index + 1) % vertices.length];
        const crossesLine = y0 <= y ? y < y1 : y1 <= y;
        if (!crossesLine) return;
        crossings.push(x0 + ((y - y0) * (x1 - x0)) / (y1 - y0));
    });
    return crossings.sort((a, b) => a - b);
}
