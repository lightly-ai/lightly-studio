import { createInfiniteQuery, createQuery } from '@tanstack/svelte-query';
import { readImages } from '$lib/api/lightly_studio_local';
import {
    buildRequestBody,
    createImagesInfiniteOptions,
    type ImagesInfiniteParams
} from '$lib/hooks/useImagesInfinite';

// Subscribe to the grid count without requesting a second page of images.
export function observeSamplingGrid(getView: () => ImagesInfiniteParams) {
    return createInfiniteQuery(() => ({
        ...createImagesInfiniteOptions(getView()),
        enabled: false
    }));
}

export function usePreviewMatchCount(
    collectionId: string,
    ids: string[],
    getView: () => ImagesInfiniteParams,
    isCurrent: () => boolean
) {
    return createQuery(() => {
        const view = getView();
        const body = buildRequestBody(view, 0);
        const members = body.sample_ids && new Set(body.sample_ids);
        const sample_ids = members ? ids.filter((id) => members.has(id)) : ids;
        const request = { ...body, sample_ids, pagination: { offset: 0, limit: 1 } };
        return {
            queryKey: ['sampling-preview-match-count', collectionId, request],
            enabled:
                !isCurrent() &&
                view.collection_id === collectionId &&
                (view.mode !== 'classifier' || !!view.classifierSamples),
            queryFn: async ({ signal }) => {
                if (!sample_ids.length) return 0;
                const { data } = await readImages({
                    path: { collection_id: collectionId },
                    body: request,
                    signal,
                    throwOnError: true
                });
                return data.total_count;
            }
        };
    });
}
