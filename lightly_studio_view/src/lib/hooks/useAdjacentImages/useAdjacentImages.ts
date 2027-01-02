import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
import { get } from 'svelte/store';
import { useAdjacentSamples } from '../useAdjacentSamples/useAdjacentSamples';
import { useImageFilters } from '../useImageFilters/useImageFilters';
import { useGlobalStorage } from '../useGlobalStorage';

export const useAdjacentImages = (
    getParams: () => { sampleId: string; collectionId: string; enabled?: boolean }
) => {
    const { imageFilter, imageSortBy } = useImageFilters();
    const { textEmbedding } = useGlobalStorage();

    return useAdjacentSamples(() => {
        const { sampleId, collectionId, enabled } = getParams();
        const filter = get(imageFilter);
        const embedding = get(textEmbedding);
        const sortBy = embedding ? undefined : (get(imageSortBy) ?? undefined);
        return {
            sampleId,
            enabled,
            body: {
                sample_type: SampleType.IMAGE,
                collection_id: collectionId,
                filters: filter ? { ...filter, filter_type: 'image' } : { filter_type: 'image' },
                text_embedding: embedding?.embedding,
                sort_by: sortBy
            }
        };
    });
};
