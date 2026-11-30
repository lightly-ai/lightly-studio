<script lang="ts">
    import { Tooltip } from '$lib/components/ui/tooltip';
    import TileFieldChip from '$lib/components/TileFieldChip/TileFieldChip.svelte';
    import { countFittingChips } from './countFittingChips';
    import type { TileChip } from './getTileChips';

    interface Props {
        chips: TileChip[];
    }

    const { chips }: Props = $props();

    // The Tailwind `gap-1` between chips.
    const CHIP_GAP_PX = 4;
    const MORE_CHIP_CLASS =
        'box-border flex h-5 items-center rounded bg-black/60 px-1.5 text-xs font-medium leading-5 text-white backdrop-blur-sm';

    let rowWidth = $state(0);
    const chipWidthById = $state<Record<string, number>>({});
    let moreChipWidth = $state(0);

    const fittingCount = $derived(
        countFittingChips({
            chipWidths: chips.map((chip) => chipWidthById[chip.id] ?? 0),
            available: rowWidth,
            moreWidth: moreChipWidth + CHIP_GAP_PX,
            gap: CHIP_GAP_PX
        })
    );
    const visibleChips = $derived(chips.slice(0, fittingCount));
    const hiddenChips = $derived(chips.slice(fittingCount));
</script>

{#if chips.length > 0}
    <!-- Top left, clear of the selection box on the right. -->
    <div
        bind:clientWidth={rowWidth}
        class="pointer-events-none absolute left-1 right-8 top-1 z-10 flex flex-nowrap items-start gap-1 overflow-hidden"
        data-testid="tile-field-chips"
    >
        <!-- Fades while the pointer is on the tile, so the boxes under the chips show. -->
        <div class="flex min-w-0 gap-1 transition-opacity group-hover:opacity-[.12]">
            {#each visibleChips as chip (chip.id)}
                <TileFieldChip {chip} />
            {/each}
        </div>
        {#if hiddenChips.length > 0}
            <!-- Takes the pointer for the tooltip only. Clicks and drags reach the tile. -->
            <Tooltip
                content={hiddenChips.map((chip) => chip.title).join('\n')}
                position="bottom"
                class="whitespace-pre-line"
                triggerClass="pointer-events-auto shrink-0"
                noTriggerRole
            >
                <span class={MORE_CHIP_CLASS}>+{hiddenChips.length}</span>
            </Tooltip>
        {/if}
    </div>
    <!-- An invisible copy at full width, to measure which chips fit. -->
    <div class="invisible absolute left-1 top-1 flex w-max gap-1" aria-hidden="true">
        {#each chips as chip (chip.id)}
            <div class="flex" bind:offsetWidth={chipWidthById[chip.id]}>
                <TileFieldChip {chip} />
            </div>
        {/each}
        <span class={MORE_CHIP_CLASS} bind:offsetWidth={moreChipWidth}>+{chips.length}</span>
    </div>
{/if}
