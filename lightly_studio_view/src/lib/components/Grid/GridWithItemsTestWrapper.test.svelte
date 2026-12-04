<script lang="ts">
    import { GridItem } from '$lib/components/GridItem';
    import Grid from './Grid.svelte';

    let { itemCount, columnCount }: { itemCount: number; columnCount: number } = $props();
</script>

<Grid {itemCount} {columnCount} gridProps={{ 'data-testid': 'grid' }}>
    {#snippet gridItem({ index, style, width, height })}
        <GridItem {width} {height} {style} dataIndex={index} dataTestId="grid-item-{index}">
            <span>Item {index}</span>
        </GridItem>
    {/snippet}
</Grid>
