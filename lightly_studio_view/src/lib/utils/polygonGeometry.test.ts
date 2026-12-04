import { describe, expect, it } from 'vitest';
import {
    deletePart,
    deleteVertex,
    getPartsBox,
    insertVertex,
    moveVertex,
    projectOntoSegment,
    translateParts,
    type PolygonParts,
    type PolygonPoint
} from './polygonGeometry';

const square: PolygonParts = [
    [
        [0, 0],
        [10, 0],
        [10, 10],
        [0, 10]
    ]
];
const triangle: PolygonPoint[] = [
    [20, 20],
    [30, 20],
    [25, 30]
];
const bounds = { width: 100, height: 100 };

describe('polygonGeometry', () => {
    it('getPartsBox covers all parts', () => {
        expect(getPartsBox([square[0], triangle])).toEqual({ x: 0, y: 0, width: 30, height: 30 });
    });
    it('moveVertex replaces one vertex only', () => {
        expect(moveVertex(square, 0, 2, [12, 12])).toEqual([
            [
                [0, 0],
                [10, 0],
                [12, 12],
                [0, 10]
            ]
        ]);
    });
    it('insertVertex adds the vertex after the edge start', () => {
        expect(insertVertex(square, 0, 3, [0, 5])[0]).toEqual([
            [0, 0],
            [10, 0],
            [10, 10],
            [0, 10],
            [0, 5]
        ]);
    });
    it('projectOntoSegment clamps to the segment ends', () => {
        expect(projectOntoSegment([0, 0], [10, 0], [5, 3])).toEqual([5, 0]);
        expect(projectOntoSegment([0, 0], [10, 0], [-5, 3])).toEqual([0, 0]);
    });
    it('translateParts clamps a part that fits in the image', () => {
        expect(translateParts(square, 0, [-5, 95], bounds)).toEqual([
            [
                [0, 90],
                [10, 90],
                [10, 100],
                [0, 100]
            ]
        ]);
    });
    it('translateParts does not clamp a part larger than the image', () => {
        const huge: PolygonParts = [
            [
                [-10, 0],
                [120, 0],
                [120, 50]
            ]
        ];
        expect(translateParts(huge, null, [5, 0], bounds)).toEqual([
            [
                [-5, 0],
                [125, 0],
                [125, 50]
            ]
        ]);
    });
    it('translateParts moves only the given part', () => {
        const [unmoved, moved] = translateParts([square[0], triangle], 1, [1, 1], bounds);
        expect(unmoved).toBe(square[0]);
        expect(moved).toEqual([
            [21, 21],
            [31, 21],
            [26, 31]
        ]);
    });
    it('deleteVertex removes a triangle part, and null for the last part', () => {
        expect(deleteVertex([square[0], triangle], 1, 0)).toEqual([square[0]]);
        expect(deleteVertex([triangle], 0, 0)).toBeNull();
        expect(deleteVertex(square, 0, 1)).toEqual([
            [
                [0, 0],
                [10, 10],
                [0, 10]
            ]
        ]);
    });
    it('deletePart returns null for the last part', () => {
        expect(deletePart([square[0], triangle], 0)).toEqual([triangle]);
        expect(deletePart(square, 0)).toBeNull();
    });
    it('does not mutate its input', () => {
        const parts: PolygonParts = [square[0], triangle];
        const before = structuredClone(parts);
        moveVertex(parts, 0, 1, [3, 3]);
        insertVertex(parts, 0, 1, [3, 3]);
        translateParts(parts, null, [4, 4], bounds);
        deleteVertex(parts, 0, 1);
        deletePart(parts, 0);
        expect(parts).toEqual(before);
    });
});
