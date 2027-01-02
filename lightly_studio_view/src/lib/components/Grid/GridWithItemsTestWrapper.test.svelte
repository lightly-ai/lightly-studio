<script lang="ts">
    import { GridItem } from '#lib/components/GridItem/index.ts';
    import Grid from './Grid.svelte';

    interface Props {
        itemCount: number;
        columnCount: number;
        onViewportKeyDown?: (event: KeyboardEvent) => void;
    }

    let { itemCount, columnCount, onViewportKeyDown }: Props = $props();
</script>

<Grid
    {itemCount}
    {columnCount}
    viewportProps={{ onkeydown: onViewportKeyDown }}
    gridProps={{ 'data-testid': 'grid' }}
>
    {#snippet gridItem({ index, style, width, height })}
        <GridItem {width} {height} {style} dataIndex={index} dataTestId="grid-item-{index}">
            <span>Item {index}</span>
        </GridItem>
    {/snippet}
</Grid>
