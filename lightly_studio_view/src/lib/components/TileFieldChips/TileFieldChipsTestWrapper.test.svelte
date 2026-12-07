<script lang="ts">
    import { GridItem } from '$lib/components/GridItem';
    import { TileFieldChips, type TileChip } from './index';

    let {
        chips,
        onSelect
    }: {
        chips: TileChip[];
        onSelect: (event: MouseEvent | KeyboardEvent) => void;
    } = $props();
</script>

<GridItem {onSelect}>
    <TileFieldChips {chips} tileWidth={240} />
</GridItem>
