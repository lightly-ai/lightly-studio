import type { AnnotationUpdateInput } from '#lib/api/lightly_studio_local/index.ts';
import type { BoundingBox } from '#lib/types.ts';

export type PolygonParts = NonNullable<AnnotationUpdateInput['polygons']>;
export type PolygonPoint = PolygonParts[number][number];

export type PolygonPart = ReadonlyArray<readonly [number, number]>;

export const MIN_POLYGON_PART_VERTICES = 3;

export type ImageBounds = Pick<BoundingBox, 'width' | 'height'>;

export const clampPoint = ([x, y]: PolygonPoint, bounds: ImageBounds): PolygonPoint => [
    clamp(x, 0, bounds.width),
    clamp(y, 0, bounds.height)
];

export const getPartsBox = (parts: PolygonParts): BoundingBox => {
    let [minX, minY, maxX, maxY] = [Infinity, Infinity, -Infinity, -Infinity];
    // A loop, not Math.min(...xs): a spread of a large polygon can exceed the argument limit.
    for (const [x, y] of parts.flat()) {
        minX = Math.min(minX, x);
        minY = Math.min(minY, y);
        maxX = Math.max(maxX, x);
        maxY = Math.max(maxY, y);
    }
    return { x: minX, y: minY, width: maxX - minX, height: maxY - minY };
};

export const moveVertex = (
    parts: PolygonParts,
    partIndex: number,
    vertexIndex: number,
    point: PolygonPoint
): PolygonParts =>
    mapPart(parts, partIndex, (part) =>
        part.map((vertex, index) => (index === vertexIndex ? point : vertex))
    );

/** The new vertex goes at `edgeStartIndex + 1`. */
export const insertVertex = (
    parts: PolygonParts,
    partIndex: number,
    edgeStartIndex: number,
    point: PolygonPoint
): PolygonParts =>
    mapPart(parts, partIndex, (part) => [
        ...part.slice(0, edgeStartIndex + 1),
        point,
        ...part.slice(edgeStartIndex + 1)
    ]);

/** Returns the closest point to `point` on the segment, clamped to its ends. */
export const projectOntoSegment = (
    start: PolygonPoint,
    end: PolygonPoint,
    point: PolygonPoint
): PolygonPoint => {
    const dx = end[0] - start[0];
    const dy = end[1] - start[1];
    const squaredLength = dx * dx + dy * dy;
    if (squaredLength === 0) return [start[0], start[1]];
    const along = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / squaredLength;
    const t = clamp(along, 0, 1);
    return [start[0] + t * dx, start[1] + t * dy];
};

/** Moves one part, or all parts when `partIndex` is null. Clamps the offset only if the moved box fits in bounds. */
export const translateParts = (
    parts: PolygonParts,
    partIndex: number | null,
    offset: PolygonPoint,
    bounds: ImageBounds
): PolygonParts => {
    const movedParts = partIndex === null ? parts : [parts[partIndex]];
    const box = getPartsBox(movedParts);
    const fitsInBounds = box.width <= bounds.width && box.height <= bounds.height;
    const [dx, dy] = fitsInBounds
        ? [
              clamp(offset[0], -box.x, bounds.width - box.x - box.width),
              clamp(offset[1], -box.y, bounds.height - box.y - box.height)
          ]
        : offset;
    return parts.map((part, index) =>
        partIndex === null || index === partIndex
            ? part.map(([x, y]): PolygonPoint => [x + dx, y + dy])
            : part
    );
};

/** Returns null when the annotation itself must be deleted. */
export const deleteVertex = (
    parts: PolygonParts,
    partIndex: number,
    vertexIndex: number
): PolygonParts | null => {
    const part = parts[partIndex];
    if (part.length <= MIN_POLYGON_PART_VERTICES) return deletePart(parts, partIndex);
    return mapPart(parts, partIndex, () => part.filter((_, index) => index !== vertexIndex));
};

/** Returns null when the annotation itself must be deleted. */
export const deletePart = (parts: PolygonParts, partIndex: number): PolygonParts | null => {
    if (parts.length <= 1) return null;
    return parts.filter((_, index) => index !== partIndex);
};

const clamp = (value: number, min: number, max: number): number =>
    Math.min(Math.max(value, min), max);

const mapPart = (
    parts: PolygonParts,
    partIndex: number,
    update: (part: PolygonPoint[]) => PolygonPoint[]
): PolygonParts => parts.map((part, index) => (index === partIndex ? update(part) : part));
