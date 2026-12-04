import type { PolygonParts } from './polygonGeometry';

export type PolygonSelection =
    | { level: 'annotation' }
    | { level: 'part'; partIndex: number }
    | { level: 'vertex'; partIndex: number; vertexIndex: number; fromPart: boolean };

export const ANNOTATION_LEVEL: PolygonSelection = { level: 'annotation' };

export const clickPolygonPart = (
    current: PolygonSelection,
    partIndex: number,
    partCount: number
): PolygonSelection => {
    const isSinglePart = partCount === 1;
    const isSelectedPart = current.level === 'part' && current.partIndex === partIndex;
    if (isSinglePart || isSelectedPart) return ANNOTATION_LEVEL;
    return { level: 'part', partIndex };
};

export const clickPolygonVertex = (
    current: PolygonSelection,
    partIndex: number,
    vertexIndex: number
): PolygonSelection => {
    const isSwitchingWithinPart = current.level === 'vertex' && current.partIndex === partIndex;
    const fromPart = isSwitchingWithinPart ? current.fromPart : current.level === 'part';
    return { level: 'vertex', partIndex, vertexIndex, fromPart };
};

/** Returns null when the selection is already at the annotation level. */
export const stepUpPolygonSelection = (current: PolygonSelection): PolygonSelection | null => {
    if (current.level === 'annotation') return null;
    if (current.level === 'vertex' && current.fromPart) {
        return { level: 'part', partIndex: current.partIndex };
    }
    return ANNOTATION_LEVEL;
};

/** Falls back to the annotation level when an index points past the parts. */
export const resolvePolygonSelection = (
    current: PolygonSelection,
    parts: PolygonParts
): PolygonSelection => {
    if (current.level === 'annotation') return current;
    const part = parts[current.partIndex];
    if (part === undefined) return ANNOTATION_LEVEL;
    if (current.level === 'part') return parts.length === 1 ? ANNOTATION_LEVEL : current;
    if (current.vertexIndex >= part.length) return ANNOTATION_LEVEL;
    return parts.length === 1 ? { ...current, fromPart: false } : current;
};
