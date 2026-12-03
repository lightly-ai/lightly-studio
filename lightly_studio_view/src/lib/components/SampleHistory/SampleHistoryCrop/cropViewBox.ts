import type { HistoryShape } from '../sampleHistoryRows';

type Rect = { x: number; y: number; width: number; height: number };

const CROP_ASPECT_RATIO = 2.4;
const MIN_PADDING_PX = 16;
const PADDING_FRACTION = 0.25;

/**
 * Returns the image region that shows both shapes with some context around them, in image
 * pixels. The region is wide like the side panel and stays inside the image.
 */
export function cropViewBox({
    before,
    after,
    image
}: {
    before: HistoryShape;
    after: HistoryShape;
    image: { width: number; height: number };
}): Rect {
    const union = unionRect(shapeBounds(before), shapeBounds(after));
    const padding = Math.max(
        MIN_PADDING_PX,
        PADDING_FRACTION * Math.max(union.width, union.height)
    );
    const padded = {
        x: union.x - padding,
        y: union.y - padding,
        width: union.width + 2 * padding,
        height: union.height + 2 * padding
    };
    return fitInto(widenToAspectRatio(padded), image);
}

function shapeBounds(shape: HistoryShape): Rect {
    if (shape.kind === 'box') {
        return { x: shape.x, y: shape.y, width: shape.width, height: shape.height };
    }
    const points = shape.polygons.flat();
    const xs = points.map(([x]) => x);
    const ys = points.map(([, y]) => y);
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    return { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y };
}

function unionRect(first: Rect, second: Rect): Rect {
    const x = Math.min(first.x, second.x);
    const y = Math.min(first.y, second.y);
    const right = Math.max(first.x + first.width, second.x + second.width);
    const bottom = Math.max(first.y + first.height, second.y + second.height);
    return { x, y, width: right - x, height: bottom - y };
}

function widenToAspectRatio(rect: Rect): Rect {
    const centerX = rect.x + rect.width / 2;
    const centerY = rect.y + rect.height / 2;
    const width = Math.max(rect.width, rect.height * CROP_ASPECT_RATIO);
    const height = Math.max(rect.height, rect.width / CROP_ASPECT_RATIO);
    return { x: centerX - width / 2, y: centerY - height / 2, width, height };
}

function fitInto(rect: Rect, image: { width: number; height: number }): Rect {
    const width = Math.min(rect.width, image.width);
    const height = Math.min(rect.height, image.height);
    const x = clamp(rect.x, 0, image.width - width);
    const y = clamp(rect.y, 0, image.height - height);
    return { x, y, width, height };
}

function clamp(value: number, min: number, max: number): number {
    return Math.min(Math.max(value, min), max);
}
