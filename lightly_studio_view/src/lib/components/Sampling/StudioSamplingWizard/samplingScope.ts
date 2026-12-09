import type { SamplingScope } from '$lib/api/lightly_studio_local';
import {
    buildRequestBody,
    type ImagesInfiniteParams
} from '$lib/hooks/useImagesInfinite/useImagesInfinite';

export function samplingScope(
    collectionId: string,
    params: ImagesInfiniteParams
): SamplingScope | null {
    if (params.collection_id !== collectionId) return null;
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
