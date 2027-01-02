import type { SamplingScope } from '#lib/api/lightly_studio_local/index.ts';
import { buildRequestBody, type ImagesInfiniteParams } from '#lib/hooks/useImagesInfinite/index.ts';
import type { VideoGridParams } from '#lib/hooks/useVideos/index.ts';

export type SamplingView = ImagesInfiniteParams | (VideoGridParams & { mode: 'video' });

export function samplingScope(collectionId: string, params: SamplingView): SamplingScope | null {
    if (params.collection_id !== collectionId) return null;
    if (params.mode === 'video') {
        return {
            filter: { ...params.filter, filter_type: 'video' },
            similarity_search: Boolean(params.text_embedding?.length)
        };
    }
    return imageScope(params);
}

function imageScope(params: ImagesInfiniteParams): SamplingScope | null {
    const { filters, sample_ids, text_embedding } = buildRequestBody(params, 0);
    // The grid sends classifier membership separately from its filters. An empty
    // sample_ids filter would sample the whole collection on the sampling endpoint.
    if (params.mode === 'classifier' && !sample_ids?.length) return null;
    return {
        filter: {
            ...filters,
            filter_type: 'image',
            sample_filter: sample_ids
                ? { ...filters?.sample_filter, sample_ids }
                : filters?.sample_filter
        },
        similarity_search: Boolean(text_embedding?.length)
    };
}
