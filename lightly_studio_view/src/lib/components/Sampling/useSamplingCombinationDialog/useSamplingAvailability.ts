import { createQuery } from '@tanstack/svelte-query';
import { fromStore, toStore, type Readable } from 'svelte/store';
import { countSamplingPreselectionOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import type { SamplingScope } from '$lib/api/lightly_studio_local/types.gen';

type Availability =
    | { status: 'idle' | 'eligible'; count: number }
    | { status: 'loading' | 'ineligible' | 'error'; count: null };

export function useSamplingAvailability(
    getCollectionId: () => string,
    getScope: () => SamplingScope,
    preselectedTagId: Readable<string | undefined>,
    filteredSampleCount: Readable<number>
) {
    const tag = fromStore(preselectedTagId);
    const total = fromStore(filteredSampleCount);
    const query = createQuery(() => ({
        ...countSamplingPreselectionOptions({
            path: { collection_id: getCollectionId(), tag_id: tag.current ?? '' },
            body: getScope()
        }),
        enabled: !!tag.current,
        gcTime: 0
    }));

    return toStore((): Availability => {
        if (!tag.current) return { status: 'idle', count: total.current };
        if (query.isError) return { status: 'error', count: null };
        if (!query.data || query.isFetching) return { status: 'loading', count: null };
        if (query.data.outside_filter > 0) return { status: 'ineligible', count: null };
        return { status: 'eligible', count: query.data.available };
    });
}
