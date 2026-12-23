import { matchQuery, type Query, type QueryClient } from '@tanstack/svelte-query';
import {
    getTickDetailsSequenceQueryKey,
    type getTickDetailsOptions
} from '#lib/hooks/useTickDetails/getTickDetailsOptions.ts';
import type { McapTickDetailsPrefetchParams } from './types';

type TickDetailsQueryKey = ReturnType<typeof getTickDetailsOptions>['queryKey'];

interface EvictInvalidatedTicksParams extends Pick<
    McapTickDetailsPrefetchParams,
    'getDatasetId' | 'getSequenceId'
> {
    /** Query client that owns the visible workspace cache. */
    client: QueryClient;
    /** Receives the sequence positions of the ticks whose cached details were removed. */
    onEvicted: (seqNumbers: ReadonlySet<number>) => void;
}

/**
 * Removes the cached details of a hidden tick when they are invalidated. A query shows its cached
 * data until the refetch completes, so the tick would show its old annotations first.
 *
 * Returns a function that stops the eviction.
 */
export function evictInvalidatedTicks({
    client,
    getDatasetId,
    getSequenceId,
    onEvicted
}: EvictInvalidatedTicksParams): () => void {
    const cache = client.getQueryCache();
    const candidates = new Set<Query>();

    function evictCandidates(): void {
        const evicted = [...candidates].filter(isHiddenAndInvalidated);
        candidates.clear();
        if (evicted.length === 0) return;
        for (const query of evicted) cache.remove(query);
        onEvicted(new Set(evicted.map(getSeqNumber)));
    }

    return cache.subscribe((event) => {
        const isInvalidation = event.type === 'updated' && event.action.type === 'invalidate';
        // A tick that the user leaves during its refetch goes back to its old data.
        const isHiding = event.type === 'observerRemoved';
        if (!isInvalidation && !isHiding) return;
        if (!isHiddenAndInvalidated(event.query)) return;
        const queryKey = getTickDetailsSequenceQueryKey({
            datasetId: getDatasetId(),
            sequenceId: getSequenceId()
        });
        if (!matchQuery({ queryKey }, event.query)) return;
        // One mutation invalidates many ticks, so evict them together after the current task.
        if (candidates.size === 0) queueMicrotask(evictCandidates);
        candidates.add(event.query);
    });
}

function isHiddenAndInvalidated(query: Query): boolean {
    return query.state.isInvalidated && !query.isActive();
}

function getSeqNumber(query: Query): number {
    const [{ path }] = query.queryKey as TickDetailsQueryKey;
    return path.seq_number;
}
