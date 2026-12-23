import { describe, expect, it } from 'vitest';
import type { PolygonPoint } from '#lib/utils/index.ts';
import {
    canClosePolygon,
    doesTraceClose,
    getAddPartTarget,
    isClosingClick,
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
        expect(shouldAddTracePoint([0, 0], [32, 0], 0.5)).toBe(true);
        expect(shouldAddTracePoint([0, 0], [31, 0], 0.5)).toBe(false);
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

describe('isClosingClick', () => {
    it('needs three vertices and a point on the first vertex', () => {
        expect(isClosingClick(TRIANGLE, [4, 0], 2)).toBe(true);
        expect(isClosingClick(TRIANGLE.slice(0, 2), [4, 0], 2)).toBe(false);
        expect(isClosingClick(TRIANGLE, [50, 50], 2)).toBe(false);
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

describe('getAddPartTarget', () => {
    const params = { draft: null, isShiftHeld: true, editablePolygonId: 'polygon' };

    it('is the editable polygon while Shift is held', () => {
        expect(getAddPartTarget(params)).toBe('polygon');
        expect(getAddPartTarget({ ...params, isShiftHeld: false })).toBeNull();
        expect(getAddPartTarget({ ...params, editablePolygonId: undefined })).toBeNull();
    });

    it("is the draft's polygon after Shift is released", () => {
        const draft = { addPartTo: 'polygon' };

        expect(getAddPartTarget({ ...params, draft, isShiftHeld: false })).toBe('polygon');
        expect(getAddPartTarget({ ...params, draft: { addPartTo: null } })).toBeNull();
    });
});
