import { createInfiniteQuery, createQuery, hashKey } from '@tanstack/svelte-query';
import { getSamplingViewCountKey } from '$lib/hooks/useInvalidateAnnotationGridQueries';
import { readImages, type ReadImagesRequest } from '$lib/api/lightly_studio_local';
import {
    buildRequestBody,
    createImagesInfiniteOptions,
    type ImagesInfiniteParams
} from '$lib/hooks/useImagesInfinite';

export function observeSamplingGrid(getView: () => ImagesInfiniteParams) {
    return createInfiniteQuery(() => ({
        ...createImagesInfiniteOptions(getView()),
        enabled: false
    }));
}

export async function readImageCount(
    collectionId: string,
    body: ReadImagesRequest,
    signal: AbortSignal
) {
    const { data } = await readImages({
        path: { collection_id: collectionId },
        body,
        signal,
        throwOnError: true
    });
    return data.total_count;
}

export interface SamplingResult {
    ids: string[];
    view: ImagesInfiniteParams;
}

export function usePreviewMatchCount(
    result: SamplingResult | undefined,
    getView: () => ImagesInfiniteParams
) {
    const originalKey = result && hashKey(createImagesInfiniteOptions(result.view).queryKey);
    const ids = result?.ids ?? [];
    return createQuery(() => {
        const view = getView();
        const grid = createImagesInfiniteOptions(view);
        const body = buildRequestBody(view, 0);
        const members = body.sample_ids && new Set(body.sample_ids);
        const sample_ids = members ? ids.filter((id) => members.has(id)) : ids;
        const request = { ...body, sample_ids, pagination: { offset: 0, limit: 1 } };
        return {
            queryKey: [...getSamplingViewCountKey(view.collection_id), request],
            enabled:
                result?.view.collection_id === view.collection_id &&
                originalKey !== hashKey(grid.queryKey) &&
                grid.enabled !== false,
            queryFn: async ({ signal }) => {
                if (!sample_ids.length) return 0;
                return readImageCount(view.collection_id, request, signal);
            }
        };
    });
}
