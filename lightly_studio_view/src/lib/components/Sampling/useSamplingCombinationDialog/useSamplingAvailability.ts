import { createQuery } from '@tanstack/svelte-query';
import { toStore } from 'svelte/store';
import { countSamplingPreselectionQueryKey } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { countSamplingPreselection } from '#lib/api/lightly_studio_local/index.ts';
import type { SamplingScope } from '#lib/api/lightly_studio_local/types.gen.ts';

export type Availability =
    | { status: 'idle'; count: number }
    | { status: 'eligible'; count: number; retained: number }
    | { status: 'loading'; count: null; retained?: number }
    | { status: 'ineligible' | 'error'; count: null };

export function useSamplingAvailability(
    getCollectionId: () => string,
    getScope: () => SamplingScope,
    getTagId: () => string | undefined,
    getFilteredCount: () => number
) {
    const query = createQuery(() => {
        const tagId = getTagId();
        const request = {
            path: { collection_id: getCollectionId(), tag_id: tagId ?? '' },
            body: getScope()
        };
        return {
            queryKey: [...countSamplingPreselectionQueryKey(request), getFilteredCount()],
            queryFn: async ({ signal }) =>
                (await countSamplingPreselection({ ...request, signal, throwOnError: true })).data,
            enabled: !!tagId,
            gcTime: 0
        };
    });

    const availability = toStore((): Availability => {
        if (!getTagId()) return { status: 'idle', count: getFilteredCount() };
        if (query.isError) return { status: 'error', count: null };
        if (!query.data) return { status: 'loading', count: null };
        if (query.isFetching) {
            return {
                status: 'loading',
                count: null,
                retained: query.data.outside_filter === 0 ? query.data.retained : undefined
            };
        }
        if (query.data.outside_filter > 0) return { status: 'ineligible', count: null };
        return { status: 'eligible', count: query.data.available, retained: query.data.retained };
    });
    return Object.assign(availability, { retry: () => query.refetch() });
}
