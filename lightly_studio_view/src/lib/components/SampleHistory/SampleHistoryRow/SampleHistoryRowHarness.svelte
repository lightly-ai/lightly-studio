<script lang="ts">
    import {
        createSampleHistoryContext,
        type SampleHistoryContext
    } from '$lib/contexts/SampleHistory.svelte';
    import type { HistoryRow } from '../sampleHistoryRows';
    import SampleHistoryRow from './SampleHistoryRow.svelte';

    const {
        row,
        now,
        onContext
    }: { row: HistoryRow; now: Date; onContext: (context: SampleHistoryContext) => void } =
        $props();

    const context = createSampleHistoryContext();
    context.image = { url: '/sample.jpg', width: 100, height: 100 };
    $effect(() => onContext(context));
</script>

<SampleHistoryRow {row} {now} />
