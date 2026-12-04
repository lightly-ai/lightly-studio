<script lang="ts">
    import { GridItem } from '$lib/components/GridItem';
    import Grid from './Grid.svelte';

    let {
        itemCount,
        columnCount,
        onViewportKeyDown
    }: {
        itemCount: number;
        columnCount: number;
        onViewportKeyDown?: (event: KeyboardEvent) => void;
    } = $props();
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
