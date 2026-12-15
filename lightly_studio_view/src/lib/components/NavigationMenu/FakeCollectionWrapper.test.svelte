<script lang="ts">
    import type { Snippet } from 'svelte';
    import type { CollectionView } from '$lib/api/lightly_studio_local';

    interface Props {
        collection: CollectionView;
        title: string;
        fallback: Snippet<[title?: string]>;
    }

    const { collection, title, fallback }: Props = $props();
</script>

<span data-testid="fake-collection-wrapper" data-collection-id={collection.collection_id}>
    {title}
</span>
{@render fallback('Custom')}
