<script lang="ts">
    import type { ChangeLogEntryView } from '$lib/api/lightly_studio_local';
    import Spinner from '$lib/components/Spinner/Spinner.svelte';
    import SampleHistoryRow from '../SampleHistoryRow/SampleHistoryRow.svelte';
    import { groupByDay, toHistoryRows } from '../sampleHistoryRows';

    const { entries, isLoading }: { entries: ChangeLogEntryView[]; isLoading: boolean } = $props();

    const CLOCK_TICK_MS = 60_000;
    let now = $state(new Date());

    // Relative times and day groups age while the panel stays open.
    $effect(() => {
        const interval = setInterval(() => (now = new Date()), CLOCK_TICK_MS);
        return () => clearInterval(interval);
    });

    const dayGroups = $derived(groupByDay(toHistoryRows(entries), now));
</script>

<div class="flex flex-col gap-2" data-testid="sample-history-panel">
    {#if isLoading}
        <Spinner />
    {:else if dayGroups.length === 0}
        <p class="px-1 text-sm text-muted-foreground">
            No changes yet. Edits to annotations and captions show here.
        </p>
    {:else}
        {#each dayGroups as group (group.day)}
            <div class="px-1 text-xs text-muted-foreground">{group.day}</div>
            {#each group.rows as row (row.actionId)}
                <SampleHistoryRow {row} {now} />
            {/each}
        {/each}
    {/if}
</div>
