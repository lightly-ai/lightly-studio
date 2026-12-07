import { get } from 'svelte/store';
import { afterEach, describe, expect, it } from 'vitest';
import { usePolygonDraft } from './usePolygonDraft';

describe('usePolygonDraft', () => {
    afterEach(() => usePolygonDraft().cancel());

    it('has no draft at first', () => {
        expect(get(usePolygonDraft().draft)).toBeNull();
    });

    it('starts a draft with the first vertex and the sample', () => {
        const polygonDraft = usePolygonDraft();

        polygonDraft.start([1, 2], 'sample-1', null);

        expect(get(polygonDraft.draft)).toEqual({
            sampleId: 'sample-1',
            vertices: [[1, 2]],
            addPartTo: null
        });
    });

    it('remembers the annotation that gets the new part', () => {
        const polygonDraft = usePolygonDraft();

        polygonDraft.start([1, 2], 'sample-1', 'annotation-1');

        expect(get(polygonDraft.draft)?.addPartTo).toBe('annotation-1');
    });

    it('adds vertices in order', () => {
        const polygonDraft = usePolygonDraft();
        polygonDraft.start([1, 2], 'sample-1', null);

        polygonDraft.addVertex([3, 4]);

        expect(get(polygonDraft.draft)?.vertices).toEqual([
            [1, 2],
            [3, 4]
        ]);
    });

    it('ignores addVertex without a draft', () => {
        const polygonDraft = usePolygonDraft();

        polygonDraft.addVertex([3, 4]);

        expect(get(polygonDraft.draft)).toBeNull();
    });

    it('removes the last vertex', () => {
        const polygonDraft = usePolygonDraft();
        polygonDraft.start([1, 2], 'sample-1', null);
        polygonDraft.addVertex([3, 4]);

        polygonDraft.removeLastVertex();

        expect(get(polygonDraft.draft)?.vertices).toEqual([[1, 2]]);
    });

    it('cancels when the only vertex is removed', () => {
        const polygonDraft = usePolygonDraft();
        polygonDraft.start([1, 2], 'sample-1', null);

        polygonDraft.removeLastVertex();

        expect(get(polygonDraft.draft)).toBeNull();
    });

    it('cancels the draft', () => {
        const polygonDraft = usePolygonDraft();
        polygonDraft.start([1, 2], 'sample-1', null);

        polygonDraft.cancel();

        expect(get(polygonDraft.draft)).toBeNull();
    });

    it('returns the draft from take and clears it', () => {
        const polygonDraft = usePolygonDraft();
        polygonDraft.start([1, 2], 'sample-1', null);

        expect(polygonDraft.take()).toEqual({
            sampleId: 'sample-1',
            vertices: [[1, 2]],
            addPartTo: null
        });
        expect(get(polygonDraft.draft)).toBeNull();
        expect(polygonDraft.take()).toBeNull();
    });

    it('shares the draft between callers', () => {
        usePolygonDraft().start([1, 2], 'sample-1', null);

        expect(get(usePolygonDraft().draft)?.sampleId).toBe('sample-1');
    });
});
