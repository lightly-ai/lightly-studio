<script lang="ts">
    import { setQueryClientContext, type QueryClient } from '@tanstack/svelte-query';
    import type { TickDetailView, TickView } from '#lib/api/lightly_studio_local/types.gen.ts';
    import { useTickDetails } from '#lib/hooks/useTickDetails/useTickDetails.ts';
    import { useMcapTickPrefetchScheduler } from './useMcapTickPrefetchScheduler.svelte';

    interface Props {
        client: QueryClient;
        ticks: TickView[];
        currentTick: number;
        onShow: (tick: number, details: TickDetailView) => void;
        onReady: (scheduler: ReturnType<typeof useMcapTickPrefetchScheduler>) => void;
    }

    let { client, ticks, currentTick, onShow, onReady }: Props = $props();
    // svelte-ignore state_referenced_locally
    setQueryClientContext(client);
    const sequence = {
        getDatasetId: () => 'dataset-1',
        getSequenceId: () => 'sequence-1',
        getDisplayFrameId: () => 'base_link'
    };
    const scheduler = useMcapTickPrefetchScheduler({
        ...sequence,
        getTicks: () => ticks,
        getRequestId: () => 'test',
        getRanges: () => [{ startIndex: 0, endIndex: ticks.length - 1 }],
        getDelayMs: () => 0
    });
    const { tickDetails } = useTickDetails({ ...sequence, getSeqNumber: () => currentTick });

    $effect(() => onReady(scheduler));
    $effect(() => {
        if (tickDetails.data && !tickDetails.isPlaceholderData) {
            onShow(currentTick, tickDetails.data);
        }
    });
</script>
