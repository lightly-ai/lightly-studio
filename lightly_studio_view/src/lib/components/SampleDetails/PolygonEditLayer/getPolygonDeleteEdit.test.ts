import { describe, expect, it } from 'vitest';
import type { PolygonParts } from '#lib/utils/index.ts';
import { getPolygonDeleteEdit } from './getPolygonDeleteEdit';

const SQUARE: PolygonParts[number] = [
    [10, 10],
    [30, 10],
    [30, 30],
    [10, 30]
];
const TRIANGLE: PolygonParts[number] = [
    [50, 50],
    [70, 50],
    [70, 70]
];

describe('getPolygonDeleteEdit', () => {
    it('returns null at the annotation level', () => {
        expect(getPolygonDeleteEdit([SQUARE], { level: 'annotation' })).toBeNull();
    });

    it('a vertex of a larger part keeps the part selected when other parts remain', () => {
        const selection = {
            level: 'vertex',
            partIndex: 0,
            vertexIndex: 1,
            fromPart: false
        } as const;

        expect(getPolygonDeleteEdit([SQUARE, TRIANGLE], selection)).toEqual({
            next: [[SQUARE[0], SQUARE[2], SQUARE[3]], TRIANGLE],
            edit: 'delete_vertex',
            selection: { level: 'part', partIndex: 0 }
        });
    });

    it('a vertex of a single-part polygon selects the annotation level', () => {
        const selection = {
            level: 'vertex',
            partIndex: 0,
            vertexIndex: 1,
            fromPart: false
        } as const;

        expect(getPolygonDeleteEdit([SQUARE], selection)).toEqual({
            next: [[SQUARE[0], SQUARE[2], SQUARE[3]]],
            edit: 'delete_vertex',
            selection: { level: 'annotation' }
        });
    });

    it('a vertex of a triangle part deletes the part and selects the annotation level', () => {
        const selection = {
            level: 'vertex',
            partIndex: 1,
            vertexIndex: 0,
            fromPart: true
        } as const;

        expect(getPolygonDeleteEdit([SQUARE, TRIANGLE], selection)).toEqual({
            next: [SQUARE],
            edit: 'delete_vertex',
            selection: { level: 'annotation' }
        });
    });

    it('a vertex of the last triangle part returns null', () => {
        const selection = {
            level: 'vertex',
            partIndex: 0,
            vertexIndex: 0,
            fromPart: false
        } as const;

        expect(getPolygonDeleteEdit([TRIANGLE], selection)).toBeNull();
    });

    it('a part deletes the part and selects the annotation level', () => {
        expect(getPolygonDeleteEdit([SQUARE, TRIANGLE], { level: 'part', partIndex: 0 })).toEqual({
            next: [TRIANGLE],
            edit: 'delete_part',
            selection: { level: 'annotation' }
        });
    });

    it('the last part returns null', () => {
        expect(getPolygonDeleteEdit([SQUARE], { level: 'part', partIndex: 0 })).toBeNull();
    });
});
