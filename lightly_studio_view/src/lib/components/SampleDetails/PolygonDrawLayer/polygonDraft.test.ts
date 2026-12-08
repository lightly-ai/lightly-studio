import { describe, expect, it } from 'vitest';
import type { PolygonPoint } from '$lib/utils';
import {
    canClosePolygon,
    doesTraceClose,
    isOnFirstVertex,
    shouldAddTracePoint
} from './polygonDraft';

const TRIANGLE: PolygonPoint[] = [
    [0, 0],
    [100, 0],
    [0, 100]
];

describe('shouldAddTracePoint', () => {
    it('measures the spacing in screen pixels', () => {
        expect(shouldAddTracePoint([0, 0], [24, 0], 0.5)).toBe(true);
        expect(shouldAddTracePoint([0, 0], [23, 0], 0.5)).toBe(false);
    });
});

describe('canClosePolygon', () => {
    it('needs at least three vertices', () => {
        expect(canClosePolygon(TRIANGLE.slice(0, 2))).toBe(false);
        expect(canClosePolygon(TRIANGLE)).toBe(true);
    });
});

describe('isOnFirstVertex', () => {
    it('is true up to 8 screen pixels from the first vertex', () => {
        expect(isOnFirstVertex(TRIANGLE, [4, 0], 2)).toBe(true);
        expect(isOnFirstVertex(TRIANGLE, [4.5, 0], 2)).toBe(false);
    });

    it('is false without vertices', () => {
        expect(isOnFirstVertex([], [0, 0], 1)).toBe(false);
    });
});

describe('doesTraceClose', () => {
    it('closes when the trace leaves the first vertex and comes back', () => {
        expect(
            doesTraceClose(
                [
                    [50, 0],
                    [50, 50],
                    [3, 3]
                ],
                TRIANGLE,
                1
            )
        ).toBe(true);
    });

    it('does not close when the trace never left the first vertex radius', () => {
        expect(
            doesTraceClose(
                [
                    [2, 2],
                    [3, 3],
                    [1, 1]
                ],
                TRIANGLE,
                1
            )
        ).toBe(false);
    });

    it('does not close when the trace ends away from the first vertex', () => {
        expect(
            doesTraceClose(
                [
                    [50, 0],
                    [50, 50]
                ],
                TRIANGLE,
                1
            )
        ).toBe(false);
    });

    it('does not close an empty trace', () => {
        expect(doesTraceClose([], TRIANGLE, 1)).toBe(false);
    });
});
