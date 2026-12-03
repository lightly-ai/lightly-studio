<script lang="ts">
    import { useSampleHistoryContext } from '$lib/contexts/SampleHistory.svelte';
    import { getColorByLabel } from '$lib/utils';
    import { cn } from '$lib/utils/shadcn';
    import { formatRelativeTime, type HistoryRow } from '../sampleHistoryRows';
    import SampleHistoryRowDetails from './SampleHistoryRowDetails.svelte';

    const { row, now }: { row: HistoryRow; now: Date } = $props();

    const ghostContext = useSampleHistoryContext();
    let isExpanded = $state(false);

    // A row that unmounts while hovered gets no mouseleave, for example on navigation.
    $effect(() => hideGhost);

    function showGhost() {
        if (!ghostContext) return;
        ghostContext.ghost = row.ghost;
        ghostContext.labelName = row.labelName;
        ghostContext.annotationId = row.annotationId;
    }

    function hideGhost() {
        if (!ghostContext) return;
        ghostContext.ghost = null;
        ghostContext.labelName = null;
        ghostContext.annotationId = null;
    }
</script>

<button
    type="button"
    class={cn(
        'w-full rounded-sm bg-card px-4 py-2 text-left text-sm hover:bg-accent/50',
        !row.hasNetChange && 'opacity-60'
    )}
    data-testid="sample-history-row"
    aria-expanded={isExpanded}
    onclick={() => (isExpanded = !isExpanded)}
    onmouseenter={showGhost}
    onmouseleave={hideGhost}
>
    <div class="flex items-center gap-2">
        {#if row.labelName}
            <span
                class="size-3 shrink-0 rounded-sm border-2"
                style:border-color={getColorByLabel(row.labelName, 1).color}
            ></span>
        {/if}
        <span class="min-w-0 truncate">{row.title}</span>
        <span class="shrink-0 rounded border border-border px-1.5 text-xs text-muted-foreground">
            {row.verb}
        </span>
        <span class="ml-auto shrink-0 text-xs text-muted-foreground">
            {formatRelativeTime(row.createdAt, now)}
        </span>
    </div>
    <div class="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground">
        {#if row.actor.kind === 'user'}
            <span
                class="flex size-4 items-center justify-center rounded-full bg-muted text-[9px] font-semibold text-foreground"
            >
                {row.actor.initials}
            </span>
            <span class="truncate">{row.actor.name}</span>
        {:else}
            <span class="rounded bg-muted px-1.5 font-semibold text-foreground">
                {row.actor.label}
            </span>
        {/if}
    </div>
    {#if row.subtitle}
        <div class="mt-1 truncate text-xs text-muted-foreground">{row.subtitle}</div>
    {/if}
    {#if isExpanded}
        <SampleHistoryRowDetails {row} />
    {/if}
</button>
