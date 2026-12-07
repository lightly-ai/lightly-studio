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

    it('canStepUp is false when nothing is selected', () => {
        expect(usePolygonSelection().canStepUp('a1')).toBe(false);
    });

    it('canStepUp is false at the annotation level', () => {
        const { set, canStepUp } = usePolygonSelection();
        set('a1', { level: 'annotation' });

        expect(canStepUp('a1')).toBe(false);
    });

    it('stepUp leaves the selection of another annotation unchanged', () => {
        const { selection, set, canStepUp, stepUp } = usePolygonSelection();
        set('a1', { level: 'part', partIndex: 0 });

        expect(canStepUp('a2')).toBe(false);
        stepUp('a2');
        expect(get(selection)?.selection).toEqual({ level: 'part', partIndex: 0 });
    });

    it('stepUp moves a part selection to the annotation level', () => {
        const { selection, set, canStepUp, stepUp } = usePolygonSelection();
        set('a1', { level: 'part', partIndex: 0 });

        expect(canStepUp('a1')).toBe(true);
        stepUp('a1');
        expect(get(selection)).toEqual({ annotationId: 'a1', selection: { level: 'annotation' } });
        expect(canStepUp('a1')).toBe(false);
    });

    it('stepUp moves a vertex picked from a part back to the part', () => {
        const { selection, set, stepUp } = usePolygonSelection();
        set('a1', { level: 'vertex', partIndex: 2, vertexIndex: 1, fromPart: true });

        stepUp('a1');

        expect(get(selection)?.selection).toEqual({ level: 'part', partIndex: 2 });
    });

    it('clear empties the store', () => {
        const { selection, set, clear } = usePolygonSelection();
        set('a1', { level: 'part', partIndex: 0 });

        clear();

        expect(get(selection)).toBeNull();
    });
});
