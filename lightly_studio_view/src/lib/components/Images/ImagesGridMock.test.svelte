<script lang="ts">
    import type { Snippet } from 'svelte';

    interface Props {
        itemCount: number;
        gridItem: Snippet<[{ index: number; style: string; width: number; height: number }]>;
        footerItem?: Snippet;
        onScroll: (event: Event) => void;
        gridProps: { 'data-testid': string };
        columnCount: number;
        initialScrollPosition: number;
        scrollResetKey: string;
        [key: string]: unknown;
    }

    let {
        itemCount,
        gridItem,
        footerItem,
        onScroll,
        gridProps,
        columnCount,
        initialScrollPosition,
        scrollResetKey
    }: Props = $props();
</script>

<div
    data-testid={gridProps['data-testid']}
    data-column-count={columnCount}
    data-initial-scroll-position={initialScrollPosition}
    data-scroll-reset-key={scrollResetKey}
    onscroll={onScroll}
>
    {#each Array.from({ length: itemCount }, (_, i) => i) as index (index)}
        {@render gridItem({ index, style: '', width: 200, height: 150 })}
    {/each}
    {#if footerItem}
        {@render footerItem()}
    {/if}
</div>
