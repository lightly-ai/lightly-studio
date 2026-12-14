import { createQueries, queryOptions } from '@tanstack/svelte-query';
import type { ReadImagesRequest } from '$lib/api/lightly_studio_local';
import { buildRequestBody, type ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import { getSamplingViewCountKey } from '$lib/hooks/useInvalidateAnnotationGridQueries';
import { readImageCount } from '../samplingViewCounts';

function missingValues(view: ImagesInfiniteParams, field: string) {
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
                    { key: field, op: 'in', value: [null] }
                ]
            }
        },
        pagination: { offset: 0, limit: 1 }
    };
    return queryOptions({
        queryKey: [...getSamplingViewCountKey(view.collection_id), request],
        queryFn: ({ signal }) => readImageCount(view.collection_id, request, signal)
    });
}

export function useNumericCoverage(getView: () => ImagesInfiniteParams, getFields: () => string[]) {
    const counts = createQueries(() => ({
        queries: getFields().map((field) => missingValues(getView(), field))
    }));
    const checking = () => counts.some((count) => count.fetchStatus !== 'idle');
    return {
        get valid() {
            return (
                counts.length === getFields().length &&
                counts.every((count) => count.isSuccess && count.data === 0)
            );
        },
        get checking() {
            return checking();
        },
        get reason() {
            if (checking()) return 'Checking numeric field coverage…';
            if (counts.some((count) => count.isError))
                return 'Could not check numeric field coverage.';
            const index = counts.findIndex((count) => count.data);
            if (index !== -1)
                return `Some images in this view have no value for ${getFields()[index]}. Choose another field or narrow the view.`;
        },
        get retry() {
            const failed = counts.filter((count) => count.isError);
            return failed.length && !checking()
                ? () => Promise.all(failed.map((count) => count.refetch()))
                : undefined;
        }
    };
}
