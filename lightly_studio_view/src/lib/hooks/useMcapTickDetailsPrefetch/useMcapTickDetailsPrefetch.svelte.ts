import { onDestroy } from 'svelte';
import { useQueryClient } from '@tanstack/svelte-query';
import { createMcapTickPrefetchExecutor } from './createMcapTickPrefetchExecutor';
import { evictInvalidatedTicks } from './evictInvalidatedTicks';
import { getBufferedTickRanges } from './getBufferedTickRanges';
import type { McapTickDetailsPrefetchParams, TickRange } from './types';

/** Executes requested tick ranges with bounded concurrency and exposes prefetch state. */
export const useMcapTickDetailsPrefetch = (params: McapTickDetailsPrefetchParams) => {
    const client = useQueryClient();
    let bufferedRanges = $state<TickRange[]>([]);
    let errors = $state<Map<number, unknown>>(new Map());
    let evictionCount = $state(0);

    const executor = createMcapTickPrefetchExecutor({
        ...params,
        client,
        onStateChange: (completed, nextErrors) => {
            bufferedRanges = getBufferedTickRanges(completed);
            errors = new Map(nextErrors);
        }
    });

    const stopEviction = evictInvalidatedTicks({
        client,
        getDatasetId: params.getDatasetId,
        getSequenceId: params.getSequenceId,
        onEvicted: (seqNumbers) => {
            executor.forgetTicks(seqNumbers);
            evictionCount += 1;
        }
    });
    onDestroy(stopEviction);

    return {
        cancel: executor.cancel,
        prefetchRanges: executor.prefetchRanges,
        get bufferedRanges() {
            return bufferedRanges;
        },
        get errors() {
            return errors;
        },
        /** Increases each time buffered ticks are evicted and must load again. */
        get evictionCount() {
            return evictionCount;
        }
    };
};
