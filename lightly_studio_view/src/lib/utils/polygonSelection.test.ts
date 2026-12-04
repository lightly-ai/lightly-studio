import { describe, expect, it } from 'vitest';
import type { PolygonParts } from './polygonGeometry';
import {
    ANNOTATION_LEVEL,
    clickPolygonPart,
    clickPolygonVertex,
    resolvePolygonSelection,
    stepUpPolygonSelection
} from './polygonSelection';

const square: PolygonParts = [
    [
        [0, 0],
        [10, 0],
        [10, 10],
        [0, 10]
    ]
];

describe('polygonSelection', () => {
    it('a polygon with one part has no part level', () => {
        expect(clickPolygonPart(ANNOTATION_LEVEL, 0, 1)).toEqual(ANNOTATION_LEVEL);
    });
    it('a click on a part of a polygon selects that part', () => {
        expect(clickPolygonPart(ANNOTATION_LEVEL, 1, 2)).toEqual({ level: 'part', partIndex: 1 });
        expect(clickPolygonPart({ level: 'part', partIndex: 0 }, 1, 2)).toEqual({
            level: 'part',
            partIndex: 1
        });
    });
    it('a click on the selected part selects the whole polygon', () => {
        expect(clickPolygonPart({ level: 'part', partIndex: 1 }, 1, 2)).toEqual(ANNOTATION_LEVEL);
    });
    it('a click on a part while a vertex is selected selects the part', () => {
        const vertex = clickPolygonVertex(ANNOTATION_LEVEL, 0, 1);
        expect(clickPolygonPart(vertex, 1, 2)).toEqual({ level: 'part', partIndex: 1 });
        expect(clickPolygonPart(vertex, 0, 1)).toEqual(ANNOTATION_LEVEL);
    });
    it('Esc from a vertex returns to the level it was picked from', () => {
        const fromPart = clickPolygonVertex({ level: 'part', partIndex: 1 }, 1, 2);
        expect(stepUpPolygonSelection(fromPart)).toEqual({ level: 'part', partIndex: 1 });
        expect(stepUpPolygonSelection(clickPolygonVertex(ANNOTATION_LEVEL, 0, 2))).toEqual(
            ANNOTATION_LEVEL
        );
        expect(stepUpPolygonSelection({ level: 'part', partIndex: 1 })).toEqual(ANNOTATION_LEVEL);
        expect(stepUpPolygonSelection(ANNOTATION_LEVEL)).toBeNull();
    });
    it('switching vertices within a part keeps the level the selection came from', () => {
        const first = clickPolygonVertex({ level: 'part', partIndex: 1 }, 1, 0);
        const second = clickPolygonVertex(first, 1, 2);
        expect(stepUpPolygonSelection(second)).toEqual({ level: 'part', partIndex: 1 });
    });
    it('a selection past the parts falls back to the annotation level', () => {
        expect(resolvePolygonSelection({ level: 'part', partIndex: 1 }, square)).toEqual(
            ANNOTATION_LEVEL
        );
        expect(
            resolvePolygonSelection(
                { level: 'vertex', partIndex: 0, vertexIndex: 4, fromPart: false },
                square
            )
        ).toEqual(ANNOTATION_LEVEL);
    });
    it('a polygon left with one part has no part level', () => {
        expect(resolvePolygonSelection({ level: 'part', partIndex: 0 }, square)).toEqual(
            ANNOTATION_LEVEL
        );
        expect(
            resolvePolygonSelection(
                { level: 'vertex', partIndex: 0, vertexIndex: 1, fromPart: true },
                square
            )
        ).toEqual({ level: 'vertex', partIndex: 0, vertexIndex: 1, fromPart: false });
    });
});
