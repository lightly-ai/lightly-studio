<script lang="ts">
    import { createSampleHistoryContext } from '$lib/contexts/SampleHistory.svelte';
    import type { HistoryGhost } from '../sampleHistoryRows';
    import SampleHistoryGhost from './SampleHistoryGhost.svelte';

    const { ghost }: { ghost: HistoryGhost | null } = $props();

    const context = createSampleHistoryContext();
    $effect(() => {
        context.ghost = ghost;
        context.labelName = 'toilet';
    });
</script>

<svg><SampleHistoryGhost /></svg>
