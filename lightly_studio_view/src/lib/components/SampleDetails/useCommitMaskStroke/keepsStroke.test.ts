import { describe, expect, it } from 'vitest';
import { keepsStroke } from './keepsStroke';

const MASK = new Uint8Array([1]);
const hasMask = () => MASK;
const noMask = () => null;

describe('keepsStroke', () => {
    it('keeps a stroke without a target while nothing is selected', () => {
        const selection = { annotationId: null, lastCreatedAnnotationId: null };
        expect(keepsStroke(null, selection, noMask)).toBe(true);
    });

    it('keeps a stroke without a target when a create selects its annotation', () => {
        const selection = { annotationId: 'created-1', lastCreatedAnnotationId: 'created-1' };
        expect(keepsStroke(null, selection, noMask)).toBe(true);
    });

    it('ends a stroke without a target when the user selects an annotation', () => {
        const selection = { annotationId: 'annotation-1', lastCreatedAnnotationId: 'created-1' };
        expect(keepsStroke(null, selection, hasMask)).toBe(false);
    });

    it('keeps a stroke on the selected annotation while the store has its mask', () => {
        const selection = { annotationId: 'annotation-1', lastCreatedAnnotationId: null };
        expect(keepsStroke('annotation-1', selection, hasMask)).toBe(true);
        expect(keepsStroke('annotation-1', selection, noMask)).toBe(false);
    });

    it('ends a stroke on an annotation when the selection changes', () => {
        const selection = { annotationId: 'annotation-2', lastCreatedAnnotationId: null };
        expect(keepsStroke('annotation-1', selection, hasMask)).toBe(false);
    });
});
