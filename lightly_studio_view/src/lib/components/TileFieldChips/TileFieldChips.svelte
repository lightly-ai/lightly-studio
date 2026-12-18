<script lang="ts">
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';
    import { cn } from '#lib/utils/index.ts';
    import { countFittingChipsInRows } from './countFittingChipsInRows';
    import type { TileChip } from './getTileChips';
    import HiddenChipLines from './HiddenChipLines/HiddenChipLines.svelte';
    import TileFieldChip from './TileFieldChip/TileFieldChip.svelte';

    interface Props {
        chips: TileChip[];
        /** Picks the chip size. */
        tileWidth: number;
        /** A filename bar on the bottom edge lifts the row above it. */
        hasBottomOverlay?: boolean;
        /** A value badge in the bottom-right corner narrows the row. */
        hasRightOverlay?: boolean;
    }

    const { chips, tileWidth, hasBottomOverlay = false, hasRightOverlay = false }: Props = $props();

    // Set as the gap of the row, so the layout and the fit count use the same value.
    const CHIP_GAP_PX = 4;
    const MAX_ROWS = 2;
    const SMALL_CHIPS_BELOW_TILE_WIDTH_PX = 220;
    const MEASURE_SLACK_PX = 1;

    let rowWidth = $state(0);
    const chipWidthById = $state<Record<string, number>>({});
    let moreChipWidth = $state(0);

    const size = $derived(tileWidth < SMALL_CHIPS_BELOW_TILE_WIDTH_PX ? 'small' : 'default');

    const fittingCount = $derived(
        countFittingChipsInRows({
            // 1px slack per chip: each measured width is rounded, and the errors add up in a row.
            chipWidths: chips.map((chip) => (chipWidthById[chip.id] ?? 0) + MEASURE_SLACK_PX),
            rowWidth,
            moreChipWidth: moreChipWidth + MEASURE_SLACK_PX,
            gap: CHIP_GAP_PX,
            maxRows: MAX_ROWS
        })
    );
    const visibleChips = $derived(chips.slice(0, fittingCount));
    const hiddenChips = $derived(chips.slice(fittingCount));
</script>

{#if chips.length > 0}
    <div
        bind:clientWidth={rowWidth}
        class={cn(
            'pointer-events-none absolute left-1 z-10 flex flex-wrap content-end items-end overflow-hidden',
            hasBottomOverlay ? 'bottom-8' : 'bottom-1',
            hasRightOverlay ? 'right-14' : 'right-1'
        )}
        style:gap="{CHIP_GAP_PX}px"
        data-testid="tile-field-chips"
    >
        {#each visibleChips as chip (chip.id)}
            <TileFieldChip {chip} {size} />
        {/each}
        {#if hiddenChips.length > 0}
            {#snippet hiddenChipLines()}
                <HiddenChipLines chips={hiddenChips} />
            {/snippet}
            <!-- Takes the pointer and the keyboard focus for the tooltip only. Clicks and drags reach the tile. -->
            <Tooltip
                content={hiddenChipLines}
                position="top"
                triggerClass="pointer-events-auto shrink-0"
                noTriggerRole
                triggerTabIndex={0}
            >
                <TileFieldChip chip={{ kind: 'more', text: `+${hiddenChips.length}` }} {size} />
            </Tooltip>
        {/if}
    </div>
    <!-- An invisible copy at full width, to measure each chip. +N is measured at its widest so
         that the fit count cannot change the width it depends on. -->
    <div class="invisible absolute bottom-1 left-1 flex w-max" aria-hidden="true">
        {#each chips as chip (chip.id)}
            <div class="flex" bind:offsetWidth={chipWidthById[chip.id]}>
                <TileFieldChip {chip} {size} />
            </div>
        {/each}
        <div class="flex" bind:offsetWidth={moreChipWidth}>
            <TileFieldChip chip={{ kind: 'more', text: `+${chips.length}` }} {size} />
        </div>
    </div>
{/if}
