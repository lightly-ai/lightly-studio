<script lang="ts">
    import { GridItem } from '#lib/components/GridItem/index.ts';
    import { TileFieldChips, type TileChip } from './index';

    interface Props {
        chips: TileChip[];
        onSelect: (event: MouseEvent | KeyboardEvent) => void;
    }

    let { chips, onSelect }: Props = $props();
</script>

<GridItem {onSelect}>
    <TileFieldChips {chips} tileWidth={240} />
</GridItem>
