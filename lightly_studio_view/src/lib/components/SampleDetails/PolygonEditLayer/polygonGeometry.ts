import type { BoundingBox } from '$lib/types';

export type Point = [number, number];
export type Part = Point[];
export type Polygons = Part[];

interface ImageSize {
    width: number;
    height: number;
}

const MIN_PART_VERTICES = 3;

export const clampPoint = ([x, y]: Point, image: ImageSize): Point => [
    Math.min(Math.max(x, 0), image.width),
    Math.min(Math.max(y, 0), image.height)
];

export const getPointsBox = (points: Point[]): BoundingBox => {
    const xs = points.map(([x]) => x);
    const ys = points.map(([, y]) => y);
    const x = Math.min(...xs);
    const y = Math.min(...ys);
    return { x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y };
};

export const moveVertex = (
    polygons: Polygons,
    partIndex: number,
    vertexIndex: number,
    point: Point
): Polygons =>
    polygons.map((part, i) =>
        i === partIndex ? part.map((vertex, j) => (j === vertexIndex ? point : vertex)) : part
    );

/** Inserts `point` after the vertex at `afterIndex`. */
export const insertVertex = (
    polygons: Polygons,
    partIndex: number,
    afterIndex: number,
    point: Point
): Polygons =>
    polygons.map((part, i) =>
        i === partIndex
            ? [...part.slice(0, afterIndex + 1), point, ...part.slice(afterIndex + 1)]
            : part
    );

export const deletePart = (polygons: Polygons, partIndex: number): Polygons =>
    polygons.filter((_, i) => i !== partIndex);

/** Removes a vertex. A triangle loses the whole part, since a part keeps at least 3 vertices. */
export const deleteVertex = (
    polygons: Polygons,
    partIndex: number,
    vertexIndex: number
): Polygons => {
    if (polygons[partIndex].length <= MIN_PART_VERTICES) return deletePart(polygons, partIndex);
    return polygons.map((part, i) =>
        i === partIndex ? part.filter((_, j) => j !== vertexIndex) : part
    );
};

/** Moves the parts in `partIndices` by the delta. */
export const translateParts = (
    polygons: Polygons,
    partIndices: number[],
    [dx, dy]: Point
): Polygons =>
    polygons.map((part, i) =>
        partIndices.includes(i) ? part.map(([x, y]): Point => [x + dx, y + dy]) : part
    );

/**
 * Limits a move delta so the moved points stay inside the image. Points whose box does not fit
 * the image move freely, since no position would keep them inside.
 */
export const clampDelta = (points: Point[], [dx, dy]: Point, image: ImageSize): Point => {
    const box = getPointsBox(points);
    const fits = box.width <= image.width && box.height <= image.height;
    if (!fits) return [dx, dy];
    return [
        Math.min(Math.max(dx, -box.x), image.width - box.x - box.width),
        Math.min(Math.max(dy, -box.y), image.height - box.y - box.height)
    ];
};

/** The point of the segment from `a` to `b` that is closest to `point`. */
export const projectOntoSegment = ([px, py]: Point, [ax, ay]: Point, [bx, by]: Point): Point => {
    const [dx, dy] = [bx - ax, by - ay];
    const lengthSquared = dx * dx + dy * dy;
    if (lengthSquared === 0) return [ax, ay];
    const t = ((px - ax) * dx + (py - ay) * dy) / lengthSquared;
    const clampedT = Math.min(Math.max(t, 0), 1);
    return [ax + clampedT * dx, ay + clampedT * dy];
};

export const partToSvgPath = (part: Part): string =>
    `M${part.map(([x, y]) => `${x},${y}`).join('L')}Z`;
