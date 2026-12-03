import { describe, expect, it } from 'vitest';
import {
    getAnnotationHighlight,
    getDrawerLabel,
    isPanEnabled,
    reuseUnchangedAnnotations
} from './SampleDetailsImageContainer.helpers';
import type { AnnotationView } from '$lib/api/lightly_studio_local';

const params = {
    isDrawing: false,
    isErasing: false,
    blocksPan: false
};

describe('isPanEnabled', () => {
    it('enables panning without an active drawing tool', () => {
        expect(isPanEnabled(params)).toBe(true);
    });

    it('disables panning while drawing or erasing', () => {
        expect(isPanEnabled({ ...params, isDrawing: true })).toBe(false);
        expect(isPanEnabled({ ...params, isErasing: true })).toBe(false);
    });

    it('disables panning for an assisted labeling tool that blocks it', () => {
        expect(isPanEnabled({ ...params, blocksPan: true })).toBe(false);
    });
});

describe('reuseUnchangedAnnotations', () => {
    const box = (sample_id: string, x: number) =>
        ({ sample_id, created_at: new Date(0), object_detection_details: { x } }) as AnnotationView;

    it('keeps unchanged annotations and takes changed or new ones', () => {
        const previous = [box('a', 1), box('b', 1)];
        const next = reuseUnchangedAnnotations(previous, [box('a', 1), box('b', 2), box('c', 1)]);

        expect(next[0]).toBe(previous[0]);
        expect(next[1]).not.toBe(previous[1]);
        expect(next.map((annotation) => annotation.sample_id)).toEqual(['a', 'b', 'c']);
    });
});

describe('getDrawerLabel', () => {
    it('uses the sticky class when nothing is selected', () => {
        expect(
            getDrawerLabel({ isAnnotationSelected: false, contextLabel: 'cat', stickyClass: 'dog' })
        ).toBe('dog');
    });

    it('has no class when nothing is selected and no class is sticky', () => {
        expect(
            getDrawerLabel({
                isAnnotationSelected: false,
                contextLabel: 'cat',
                stickyClass: undefined
            })
        ).toBeNull();
    });

    it('uses the class of the selected annotation', () => {
        expect(
            getDrawerLabel({ isAnnotationSelected: true, contextLabel: 'cat', stickyClass: 'dog' })
        ).toBe('cat');
    });
});

describe('getAnnotationHighlight', () => {
    it('highlights nothing when no annotation is selected or focused', () => {
        expect(
            getAnnotationHighlight({
                annotationId: 'a1',
                selectedAnnotationId: null,
                focusedAnnotationId: null
            })
        ).toBe('auto');
    });

    it('highlights the selected annotation and disables the others', () => {
        const params = { selectedAnnotationId: 'a1', focusedAnnotationId: null };

        expect(getAnnotationHighlight({ ...params, annotationId: 'a1' })).toBe('active');
        expect(getAnnotationHighlight({ ...params, annotationId: 'a2' })).toBe('disabled');
    });

    it('lets the annotation of a hovered history row win over the selection', () => {
        const params = { selectedAnnotationId: 'a1', focusedAnnotationId: 'a2' };

        expect(getAnnotationHighlight({ ...params, annotationId: 'a2' })).toBe('active');
        expect(getAnnotationHighlight({ ...params, annotationId: 'a1' })).toBe('disabled');
    });
});
