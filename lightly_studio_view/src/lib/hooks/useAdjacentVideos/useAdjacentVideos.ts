import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
import { get } from 'svelte/store';
import { useAdjacentSamples } from '../useAdjacentSamples/useAdjacentSamples';
import { useGlobalStorage } from '../useGlobalStorage';
import { useVideoFilters } from '../useVideoFilters/useVideoFilters';

export const useAdjacentVideos = (getParams: () => { sampleId: string; collectionId: string }) => {
    const { videoFilter, videoSortBy } = useVideoFilters();
    const { textEmbedding } = useGlobalStorage();

    return useAdjacentSamples(() => {
        const { sampleId, collectionId } = getParams();
        const filter = get(videoFilter);
        const embedding = get(textEmbedding);
        const sortBy = embedding ? undefined : (get(videoSortBy) ?? undefined);
        return {
            sampleId,
            body: {
                sample_type: SampleType.VIDEO,
                collection_id: collectionId,
                filters: filter
                    ? { filter_type: 'video' as const, ...filter }
                    : { filter_type: 'video' as const },
                text_embedding: embedding?.embedding,
                sort_by: sortBy
            }
        };
    });
};
