<script lang="ts">
    import SampleHistoryCrop from '../SampleHistoryCrop/SampleHistoryCrop.svelte';
    import type { HistoryRow } from '../sampleHistoryRows';

    const {
        row
    }: {
        row: Pick<
            HistoryRow,
            'diffs' | 'shapeChanged' | 'shapeDiff' | 'labelName' | 'records' | 'hasNetChange'
        >;
    } = $props();
    const isMultiRecord = $derived(row.records.length > 1);
    const hasChanges = $derived(
        row.diffs.length > 0 || row.shapeChanged || row.shapeDiff !== null || isMultiRecord
    );
</script>

<div
    class="mt-2 space-y-1 border-t border-border pt-2 text-xs"
    data-testid="sample-history-details"
>
    {#each row.diffs as diff (diff.field)}
        <div class="flex gap-2">
            <span class="w-16 shrink-0 text-muted-foreground">{diff.field}</span>
            <span class="text-red-400 line-through">{diff.before}</span>
            <span class="text-green-400">{diff.after}</span>
        </div>
    {/each}
    {#if row.shapeDiff}
        <SampleHistoryCrop shapeDiff={row.shapeDiff} labelName={row.labelName} />
    {/if}
    {#if row.shapeChanged}
        <div class="text-muted-foreground">shape changed</div>
    {/if}
    {#if isMultiRecord}
        {#each row.records as record, index (index)}
            <div class="flex gap-2">
                <span>{record.title}</span>
                <span class="text-muted-foreground">{record.verb}</span>
            </div>
        {/each}
    {/if}
    {#if !row.hasNetChange}
        <div class="text-muted-foreground">It ended as it started.</div>
    {:else if !hasChanges}
        <div class="text-muted-foreground">No field changes.</div>
    {/if}
</div>
