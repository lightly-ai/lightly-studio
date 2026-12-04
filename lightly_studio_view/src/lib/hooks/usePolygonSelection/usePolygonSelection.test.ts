import { afterEach, describe, expect, it } from 'vitest';
import { get } from 'svelte/store';
import { usePolygonSelection } from './usePolygonSelection';

describe('usePolygonSelection', () => {
    afterEach(() => {
        usePolygonSelection().clear();
    });

    it('is empty at first', () => {
        expect(get(usePolygonSelection().selection)).toBeNull();
    });

    it('stores the selection of an annotation', () => {
        const { selection, set } = usePolygonSelection();

        set('a1', { level: 'part', partIndex: 1 });

        expect(get(selection)).toEqual({
            annotationId: 'a1',
            selection: { level: 'part', partIndex: 1 }
        });
    });

    it('stepUp returns false when nothing is selected', () => {
        expect(usePolygonSelection().stepUp('a1')).toBe(false);
    });

    it('stepUp returns false at the annotation level', () => {
        const { set, stepUp } = usePolygonSelection();
        set('a1', { level: 'annotation' });

        expect(stepUp('a1')).toBe(false);
    });

    it('stepUp returns false for another annotation', () => {
        const { selection, set, stepUp } = usePolygonSelection();
        set('a1', { level: 'part', partIndex: 0 });

        expect(stepUp('a2')).toBe(false);
        expect(get(selection)?.selection).toEqual({ level: 'part', partIndex: 0 });
    });

    it('stepUp moves a part selection to the annotation level', () => {
        const { selection, set, stepUp } = usePolygonSelection();
        set('a1', { level: 'part', partIndex: 0 });

        expect(stepUp('a1')).toBe(true);
        expect(get(selection)).toEqual({ annotationId: 'a1', selection: { level: 'annotation' } });
        expect(stepUp('a1')).toBe(false);
    });

    it('stepUp moves a vertex picked from a part back to the part', () => {
        const { selection, set, stepUp } = usePolygonSelection();
        set('a1', { level: 'vertex', partIndex: 2, vertexIndex: 1, fromPart: true });

        expect(stepUp('a1')).toBe(true);
        expect(get(selection)?.selection).toEqual({ level: 'part', partIndex: 2 });
    });

    it('clear empties the store', () => {
        const { selection, set, clear } = usePolygonSelection();
        set('a1', { level: 'part', partIndex: 0 });

        clear();

        expect(get(selection)).toBeNull();
    });
});
