import { createQuery } from '@tanstack/svelte-query';
import { toStore } from 'svelte/store';
import { countSamplingPreselectionOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import type { SamplingScope } from '$lib/api/lightly_studio_local/types.gen';

type Availability =
    | { status: 'idle' | 'eligible'; count: number }
    | { status: 'loading' | 'ineligible' | 'error'; count: null };

export function useSamplingAvailability(
    getCollectionId: () => string,
    getScope: () => SamplingScope,
    getTagId: () => string | undefined,
    getFilteredCount: () => number
) {
    const query = createQuery(() => ({
        ...countSamplingPreselectionOptions({
            path: { collection_id: getCollectionId(), tag_id: getTagId() ?? '' },
            body: getScope()
        }),
        enabled: !!getTagId(),
        gcTime: 0
    }));

    return toStore((): Availability => {
        if (!getTagId()) return { status: 'idle', count: getFilteredCount() };
        if (query.isError) return { status: 'error', count: null };
        if (!query.data || query.isFetching) return { status: 'loading', count: null };
        if (query.data.outside_filter > 0) return { status: 'ineligible', count: null };
        return { status: 'eligible', count: query.data.available };
    });
}
