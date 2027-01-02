<script lang="ts">
    import type { Snippet } from 'svelte';

    interface Props {
        children: Snippet<[{ footer: Snippet }]>;
        status: { success: boolean };
        loader: { loadMore: () => void };
        itemCount: number;
        [key: string]: unknown;
    }

    let { children, status, loader, itemCount }: Props = $props();
</script>

{#snippet footer()}
    <button type="button" data-testid="images-load-more" onclick={loader.loadMore}>
        Load more
    </button>
{/snippet}

{#if status.success}
    <span data-testid="images-grid-ready">{itemCount} images</span>
    {@render children({ footer })}
{/if}
