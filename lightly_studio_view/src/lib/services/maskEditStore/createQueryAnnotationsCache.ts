import {
    hashKey,
    type FetchQueryOptions,
    type QueryClient,
    type QueryKey
} from '@tanstack/svelte-query';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { AnnotationsCache } from './types';

/**
 * An `AnnotationsCache` on one query of the TanStack Query cache, such as the query of
 * `readImageOptions(...)`. `selectAnnotations` reads the annotations from the query's data.
 */
export function createQueryAnnotationsCache<TQueryFnData, TError, TQueryKey extends QueryKey>(
    queryClient: QueryClient,
    query: Pick<
        FetchQueryOptions<TQueryFnData, TError, TQueryFnData, TQueryKey>,
        'queryKey' | 'queryFn'
    >,
    selectAnnotations: (data: TQueryFnData) => AnnotationView[]
): AnnotationsCache {
    const { queryKey } = query;
    const queryHash = hashKey(queryKey);
    const filters = { queryKey, exact: true };

    /** Loads that end while a reload cancels started before it, so they don't report. */
    let cancelingReloads = 0;

    async function forceLoad(): Promise<void> {
        cancelingReloads++;
        try {
            await queryClient.cancelQueries(filters);
        } finally {
            cancelingReloads--;
        }
        await queryClient.fetchQuery({ ...query, staleTime: 0 });
    }

    return {
        annotations() {
            const data = queryClient.getQueryData<TQueryFnData>(queryKey);
            return data === undefined ? [] : selectAnnotations(data);
        },
        reload() {
            forceLoad().catch(ignoreFailedLoad);
        },
        isLoading: () => queryClient.isFetching(filters) > 0,
        onLoaded(listener) {
            return queryClient.getQueryCache().subscribe((event) => {
                if (event.type !== 'updated' || event.query.queryHash !== queryHash) return;
                const isLoad = event.action.type === 'success' && !event.action.manual;
                if (isLoad && cancelingReloads === 0) listener();
            });
        }
    };
}

/** The query keeps the error, and the store reacts only to successful loads. */
function ignoreFailedLoad(): void {}
