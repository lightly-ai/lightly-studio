<script lang="ts">
    import TileFieldChip from '$lib/components/TileFieldChip/TileFieldChip.svelte';
    import type { TileChip } from './getTileChips';

    interface Props {
        chips: TileChip[];
    }

    const { chips }: Props = $props();
</script>

{#if chips.length > 0}
    <!-- Top left, clear of the selection box on the right. -->
    <div
        class="pointer-events-none absolute left-1 right-8 top-1 z-10 flex flex-nowrap items-start gap-1 overflow-hidden"
        data-testid="tile-field-chips"
    >
        {#each chips as chip (chip.id)}
            <TileFieldChip {chip} />
        {/each}
    </div>
{/if}
