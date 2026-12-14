import { createQuery } from '@tanstack/svelte-query';
import type { ReadImagesRequest } from '$lib/api/lightly_studio_local';
import { buildRequestBody, type ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import { getSamplingViewCountKey } from '$lib/hooks/useInvalidateAnnotationGridQueries';
import { readImageCount } from '../samplingViewCounts';

export function useNumericCoverage(
    getView: () => ImagesInfiniteParams,
    getField: () => string | undefined
) {
    const count = createQuery(() => {
        const view = getView();
        const field = getField();
        const { filters, sample_ids, text_embedding } = buildRequestBody(view, 0);
        const sample = filters?.sample_filter;
        const request: ReadImagesRequest = {
            sample_ids,
            text_embedding,
            filters: {
                ...filters,
                sample_filter: {
                    ...sample,
                    metadata_filters: [
                        ...(sample?.metadata_filters ?? []),
                        { key: field ?? '', op: 'in', value: [null] }
                    ]
                }
            },
            pagination: { offset: 0, limit: 1 }
        };
        return {
            queryKey: [...getSamplingViewCountKey(view.collection_id), request],
            enabled: field !== undefined,
            queryFn: ({ signal }) => readImageCount(view.collection_id, request, signal)
        };
    });
    const checking = () => getField() !== undefined && count.fetchStatus !== 'idle';
    return {
        get valid() {
            return getField() === undefined || (count.isSuccess && count.data === 0);
        },
        get checking() {
            return checking();
        },
        get reason() {
            const field = getField();
            if (field === undefined) return;
            if (checking()) return 'Checking numeric field coverage…';
            if (count.isError) return 'Could not check numeric field coverage.';
            if (count.data)
                return `Some images in this view have no value for ${field}. Choose another field or narrow the view.`;
        },
        get retry() {
            return getField() !== undefined && count.isError && !checking()
                ? () => count.refetch()
                : undefined;
        }
    };
}
