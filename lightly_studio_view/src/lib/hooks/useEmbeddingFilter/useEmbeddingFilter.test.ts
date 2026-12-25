import { describe, it, expect, beforeEach, vi } from 'vitest';
import { get, writable } from 'svelte/store';
import { useEmbeddingFilterForImages } from './useEmbeddingFilterForImages';
import { useEmbeddingFilterForVideos } from './useEmbeddingFilterForVideos';
import { clearPlotSelectionCount, setPlotSelectionCount } from './useEmbeddingPlotSelection';
import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
import { useVideoFilters } from '#lib/hooks/useVideoFilters/useVideoFilters.ts';

vi.mock('#lib/hooks/useMetadataFilters/useMetadataFilters.ts', () => ({
    createMetadataFilters: vi.fn(() => [])
}));

describe('useEmbeddingFilterForImages', () => {
    const collectionId = writable('coll-1');
    const setRangeSelection = vi.fn();

    beforeEach(() => {
        vi.clearAllMocks();
        const { updateFilterParams } = useImageFilters();
        updateFilterParams({ collection_id: 'coll-1', mode: 'normal' });
        clearPlotSelectionCount('coll-1');
        collectionId.set('coll-1');
    });

    it('isVisible is false when no region is selected', () => {
        const { isVisible, effectiveCount } = useEmbeddingFilterForImages(
            collectionId,
            setRangeSelection
        );
        expect(get(isVisible)).toBe(false);
        expect(get(effectiveCount)).toBe(0);
    });

    it('isVisible reflects the propagated plot selection count', () => {
        setPlotSelectionCount('coll-1', 2);

        const { isVisible, effectiveCount } = useEmbeddingFilterForImages(
            collectionId,
            setRangeSelection
        );
        expect(get(isVisible)).toBe(true);
        expect(get(effectiveCount)).toBe(2);
    });

    it('setVisibility(false) clears the selection', () => {
        setPlotSelectionCount('coll-1', 2);

        const { isVisible, effectiveCount, setVisibility } = useEmbeddingFilterForImages(
            collectionId,
            setRangeSelection
        );
        setVisibility(false);

        expect(get(isVisible)).toBe(false);
        expect(get(effectiveCount)).toBe(0);
        expect(setRangeSelection).toHaveBeenCalledWith('coll-1', null);
    });

    it('clearFilter clears the count and calls setRangeSelection', () => {
        setPlotSelectionCount('coll-1', 3);

        const { effectiveCount, clearFilter } = useEmbeddingFilterForImages(
            collectionId,
            setRangeSelection
        );
        clearFilter();

        expect(get(effectiveCount)).toBe(0);
        expect(setRangeSelection).toHaveBeenCalledWith('coll-1', null);
    });

    it('does not clear another collection video region during a collection transition', () => {
        const { updateFilterParams, updatePlotSelection, videoFilter } = useVideoFilters();
        updateFilterParams({ collection_id: 'coll-2', filters: {} });
        updatePlotSelection({ embeddingRegion: { polygon: [{ x: 0, y: 0 }] }, sampleIds: [] });
        setPlotSelectionCount('coll-1', 2);

        const { clearFilter, effectiveCount } = useEmbeddingFilterForVideos(
            collectionId,
            setRangeSelection
        );
        clearFilter();

        expect(get(videoFilter)?.sample_filter?.embedding_region).toEqual({
            polygon: [{ x: 0, y: 0 }]
        });
        expect(get(effectiveCount)).toBe(0);
        expect(setRangeSelection).toHaveBeenCalledWith('coll-1', null);
    });
});

describe('useEmbeddingFilterForVideos', () => {
    const collectionId = writable('coll-1');
    const setRangeSelection = vi.fn();

    beforeEach(() => {
        vi.clearAllMocks();
        const { updateFilterParams } = useVideoFilters();
        updateFilterParams({ collection_id: 'coll-1', filters: {} });
        clearPlotSelectionCount('coll-1');
    });

    it('isVisible reflects the propagated plot selection count', () => {
        const { updateFilterParams } = useVideoFilters();
        updateFilterParams({ collection_id: 'coll-1', filters: {} });
        setPlotSelectionCount('coll-1', 2);

        const { isVisible, effectiveCount } = useEmbeddingFilterForVideos(
            collectionId,
            setRangeSelection
        );
        expect(get(isVisible)).toBe(true);
        expect(get(effectiveCount)).toBe(2);
    });

    it('setVisibility(false) clears the region and selection count', () => {
        const { updateFilterParams, updatePlotSelection } = useVideoFilters();
        updateFilterParams({ collection_id: 'coll-1', filters: {} });
        updatePlotSelection({ embeddingRegion: { polygon: [{ x: 0, y: 0 }] }, sampleIds: [] });
        setPlotSelectionCount('coll-1', 2);
        const { isVisible, effectiveCount, setVisibility } = useEmbeddingFilterForVideos(
            collectionId,
            setRangeSelection
        );
        setVisibility(false);

        expect(get(isVisible)).toBe(false);
        expect(get(effectiveCount)).toBe(0);
        expect(get(useVideoFilters().videoFilter)?.sample_filter?.embedding_region).toBeUndefined();
        expect(setRangeSelection).toHaveBeenCalledWith('coll-1', null);
    });

    it('clearFilter clears the count and calls setRangeSelection', () => {
        setPlotSelectionCount('coll-1', 3);
        const { effectiveCount, clearFilter } = useEmbeddingFilterForVideos(
            collectionId,
            setRangeSelection
        );
        clearFilter();

        expect(get(effectiveCount)).toBe(0);
        expect(setRangeSelection).toHaveBeenCalledWith('coll-1', null);
    });
});
