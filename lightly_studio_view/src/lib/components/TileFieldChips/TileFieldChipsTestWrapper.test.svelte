<script lang="ts">
    import GridItem from '$lib/components/GridItem/GridItem.svelte';
    import TileFieldChips from './TileFieldChips.svelte';
    import type { TileChip } from './getTileChips';

    let {
        chips,
        onSelect
    }: {
        chips: TileChip[];
        onSelect: (event: MouseEvent | KeyboardEvent) => void;
    } = $props();
</script>

<GridItem {onSelect}>
    <TileFieldChips {chips} />
</GridItem>
