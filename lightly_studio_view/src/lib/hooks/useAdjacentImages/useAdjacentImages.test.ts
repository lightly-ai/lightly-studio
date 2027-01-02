import { beforeEach, describe, expect, it, vi } from 'vitest';
import { writable } from 'svelte/store';
import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
import type { ImageFilter, ImageSortFieldExpr } from '#lib/api/lightly_studio_local/types.gen.ts';
import type { TextEmbedding } from '../useGlobalStorage';

const useAdjacentSamplesMock = vi.fn();
const imageFilterStore = writable<ImageFilter | null>(null);
const imageSortByStore = writable<ImageSortFieldExpr[] | null>(null);
const textEmbeddingStore = writable<TextEmbedding | undefined>(undefined);

vi.mock('../useAdjacentSamples/useAdjacentSamples', () => ({
    useAdjacentSamples: (getParams: () => unknown) =>
        useAdjacentSamplesMock({ params: getParams() })
}));

vi.mock('../useImageFilters/useImageFilters', () => ({
    useImageFilters: () => ({
        imageFilter: imageFilterStore,
        imageSortBy: imageSortByStore
    })
}));

vi.mock('../useGlobalStorage', () => ({
    useGlobalStorage: () => ({
        textEmbedding: textEmbeddingStore
    })
}));

import { useAdjacentImages } from './useAdjacentImages';

describe('useAdjacentImages', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        useAdjacentSamplesMock.mockReset();
        imageFilterStore.set({
            filter_type: 'image',
            sample_filter: {}
        });
        imageSortByStore.set(null);
        textEmbeddingStore.set({ embedding: [0.12, 0.34], queryText: 'cats' });
        useAdjacentSamplesMock.mockReturnValue({ query: 'query-result' });
    });

    it('calls useAdjacentSamplesMock with image filters and text embedding and returns its result', () => {
        const result = useAdjacentImages(() => ({
            sampleId: 'sample-123',
            collectionId: 'collection-1'
        }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith({
            params: {
                sampleId: 'sample-123',
                body: {
                    sample_type: SampleType.IMAGE,
                    collection_id: 'collection-1',
                    filters: {
                        filter_type: 'image',
                        sample_filter: {}
                    },
                    text_embedding: [0.12, 0.34]
                }
            }
        });
        expect(result).toEqual({ query: 'query-result' });
    });

    it('calls useAdjacentSamplesMock with collection_id when image filters are missing', () => {
        imageFilterStore.set(null);

        useAdjacentImages(() => ({ sampleId: 'sample-789', collectionId: 'collection-1' }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith({
            params: {
                sampleId: 'sample-789',
                body: {
                    sample_type: SampleType.IMAGE,
                    collection_id: 'collection-1',
                    filters: {
                        filter_type: 'image'
                    },
                    text_embedding: [0.12, 0.34]
                }
            }
        });
    });

    it('sets text_embedding to undefined when no embedding is stored', () => {
        textEmbeddingStore.set(undefined);
        imageFilterStore.set({
            filter_type: 'image',
            sample_filter: { tag_ids: ['tag-1'] }
        });

        useAdjacentImages(() => ({ sampleId: 'sample-456', collectionId: 'collection-2' }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith({
            params: {
                sampleId: 'sample-456',
                body: {
                    sample_type: SampleType.IMAGE,
                    collection_id: 'collection-2',
                    filters: {
                        filter_type: 'image',
                        sample_filter: { tag_ids: ['tag-1'] }
                    },
                    text_embedding: undefined
                }
            }
        });
    });

    it('passes sort_by to useAdjacentSamples when imageSortBy is set and text embedding is inactive', () => {
        textEmbeddingStore.set(undefined);
        const sort: ImageSortFieldExpr[] = [
            { source: 'image', field_name: 'score', direction: 'desc' }
        ];
        imageSortByStore.set(sort);

        useAdjacentImages(() => ({ sampleId: 'sample-123', collectionId: 'collection-1' }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith(
            expect.objectContaining({
                params: expect.objectContaining({
                    body: expect.objectContaining({ sort_by: sort })
                })
            })
        );
    });

    it('passes sort_by as undefined when imageSortBy is null', () => {
        textEmbeddingStore.set(undefined);
        imageSortByStore.set(null);

        useAdjacentImages(() => ({ sampleId: 'sample-123', collectionId: 'collection-1' }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith(
            expect.objectContaining({
                params: expect.objectContaining({
                    body: expect.objectContaining({ sort_by: undefined })
                })
            })
        );
    });

    it('passes sort_by as undefined when text embedding is active, even if imageSortBy is set', () => {
        textEmbeddingStore.set({ embedding: [0.12, 0.34], queryText: 'cats' });
        const sort: ImageSortFieldExpr[] = [
            { source: 'image', field_name: 'score', direction: 'desc' }
        ];
        imageSortByStore.set(sort);

        useAdjacentImages(() => ({ sampleId: 'sample-123', collectionId: 'collection-1' }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith(
            expect.objectContaining({
                params: expect.objectContaining({
                    body: expect.objectContaining({
                        sort_by: undefined,
                        text_embedding: [0.12, 0.34]
                    })
                })
            })
        );
    });
});
