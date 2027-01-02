<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import McapSequencesGrid from './McapSequencesGrid.svelte';

    let {
        collectionId,
        sequences,
        isLoading,
        isEmpty,
        isError,
        hasNextPage,
        isFetchingNextPage,
        onLoadMore,
        onSequenceSelect,
        onSequenceOpen
    }: ComponentProps<typeof McapSequencesGrid> = $props();
</script>

<McapSequencesGrid
    {collectionId}
    {sequences}
    {isLoading}
    {isEmpty}
    {isError}
    {hasNextPage}
    {isFetchingNextPage}
    {onLoadMore}
    {onSequenceSelect}
    {onSequenceOpen}
/>
