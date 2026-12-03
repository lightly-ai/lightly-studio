<script lang="ts">
    import { useSampleHistoryContext } from '$lib/contexts/SampleHistory.svelte';
    import { getColorByLabel } from '$lib/utils';
    import SampleHistoryShape from '../SampleHistoryShape/SampleHistoryShape.svelte';

    const CREATE_COLOR = 'hsl(var(--primary))';
    const FALLBACK_COLOR = 'white';

    const historyContext = useSampleHistoryContext();

    const ghost = $derived(historyContext?.ghost ?? null);
    const stroke = $derived.by(() => {
        if (ghost?.isCreate) return CREATE_COLOR;
        const labelName = historyContext?.labelName;
        return labelName ? getColorByLabel(labelName, 1).color : FALLBACK_COLOR;
    });
</script>

{#if ghost}
    <g data-testid="sample-history-ghost">
        <SampleHistoryShape shape={ghost} {stroke} isDashed={!ghost.isCreate} />
    </g>
{/if}
