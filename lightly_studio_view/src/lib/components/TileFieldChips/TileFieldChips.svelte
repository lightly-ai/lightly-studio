<script lang="ts">
    import { Tooltip } from '$lib/components/ui/tooltip';
    import TileFieldChip from '$lib/components/TileFieldChip/TileFieldChip.svelte';
    import { cn } from '$lib/utils';
    import { countFittingChipsInRows } from './countFittingChipsInRows';
    import type { TileChip } from './getTileChips';

    interface Props {
        chips: TileChip[];
        /** A filename bar on the bottom edge lifts the row above it. */
        hasBottomOverlay?: boolean;
        /** A value badge in the bottom-right corner narrows the row. */
        hasRightOverlay?: boolean;
    }

    const { chips, hasBottomOverlay = false, hasRightOverlay = false }: Props = $props();

    const CHIP_GAP_PX = 4;
    const MAX_ROWS = 2;
    const SMALL_TILE_MAX_WIDTH_PX = 220;

    let rowWidth = $state(0);
    const chipWidthById = $state<Record<string, number>>({});
    let moreChipWidth = $state(0);

    const size = $derived(rowWidth > 0 && rowWidth < SMALL_TILE_MAX_WIDTH_PX ? 'small' : 'default');
    const moreChipClass = $derived(
        cn(
            'box-border flex shrink-0 items-center rounded bg-black/60 font-medium text-white backdrop-blur-sm',
            size === 'small' ? 'h-4 px-1 text-[10px] leading-4' : 'h-5 px-1.5 text-xs leading-5'
        )
    );

    const fittingCount = $derived(
        countFittingChipsInRows({
            chipWidths: chips.map((chip) => chipWidthById[chip.id] ?? 0),
            available: rowWidth,
            moreWidth: moreChipWidth + CHIP_GAP_PX,
            gap: CHIP_GAP_PX,
            rows: MAX_ROWS
        })
    );
    const visibleChips = $derived(chips.slice(0, fittingCount));
    const hiddenChips = $derived(chips.slice(fittingCount));
</script>

{#if chips.length > 0}
    <div
        bind:clientWidth={rowWidth}
        class={cn(
            'pointer-events-none absolute left-1 z-10 flex flex-wrap content-end items-end gap-1 overflow-hidden',
            hasBottomOverlay ? 'bottom-8' : 'bottom-1',
            hasRightOverlay ? 'right-14' : 'right-1'
        )}
        data-testid="tile-field-chips"
    >
        {#each visibleChips as chip (chip.id)}
            <TileFieldChip {chip} {size} />
        {/each}
        {#if hiddenChips.length > 0}
            <!-- Takes the pointer for the tooltip only. Clicks and drags reach the tile. -->
            <Tooltip
                content={hiddenChips.map((chip) => chip.title).join('\n')}
                position="top"
                class="whitespace-pre-line"
                triggerClass="pointer-events-auto shrink-0"
                noTriggerRole
            >
                <span class={moreChipClass}>+{hiddenChips.length}</span>
            </Tooltip>
        {/if}
    </div>
    <!-- An invisible copy at full width, to measure each chip. -->
    <div class="invisible absolute bottom-1 left-1 flex w-max gap-1" aria-hidden="true">
        {#each chips as chip (chip.id)}
            <div class="flex" bind:offsetWidth={chipWidthById[chip.id]}>
                <TileFieldChip {chip} {size} />
            </div>
        {/each}
        <span class={moreChipClass} bind:offsetWidth={moreChipWidth}>+{chips.length}</span>
    </div>
{/if}
