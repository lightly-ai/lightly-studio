<script lang="ts">
    import type { Snippet } from 'svelte';
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import { FilterActionButton } from '$lib/components/FilterActionButton';
    import FilterListRow from '../FilterListRow/FilterListRow.svelte';
    import { highlightRange, type FilterListItem } from '../filterList.helpers';
    import { rovingFocus } from '../rovingFocus';

    interface Props {
        /** The rows of the current page. */
        items: FilterListItem[];
        onToggle: (id: string) => void;
        pinnedItem?: FilterListItem & { onToggle: () => void };
        search: string;
        testId: string;
        /** Number of rows "Show more" adds. Hides the button when 0. */
        nextPageCount: number;
        onShowMore: () => void;
        leading?: Snippet<[FilterListItem]>;
        trailing?: Snippet<[FilterListItem]>;
        customRow?: Snippet<[FilterListItem]>;
        customRowId: string | null;
    }

    const {
        items,
        onToggle,
        pinnedItem,
        search,
        testId,
        nextPageCount,
        onShowMore,
        leading,
        trailing,
        customRow,
        customRowId
    }: Props = $props();
</script>

<div class="space-y-2" use:rovingFocus>
    {#if pinnedItem}
        <FilterListRow
            item={pinnedItem}
            onToggle={pinnedItem.onToggle}
            testId="{testId}-pinned"
            highlight={highlightRange(pinnedItem.label, search)}
            muted
            trailingSpacer={trailing}
        />
    {/if}
    {#each items as item (item.id)}
        {#if customRow && item.id === customRowId}
            {@render customRow(item)}
        {:else}
            <FilterListRow
                {item}
                onToggle={() => onToggle(item.id)}
                {testId}
                highlight={highlightRange(item.label, search)}
                {leading}
                {trailing}
            />
        {/if}
    {/each}
</div>
{#if nextPageCount > 0}
    <FilterActionButton label="Show {nextPageCount} more" icon={ChevronDown} onclick={onShowMore} />
{/if}
