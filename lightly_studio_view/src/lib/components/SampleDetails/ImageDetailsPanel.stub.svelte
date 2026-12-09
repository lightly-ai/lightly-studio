<script lang="ts">
    import type { Snippet } from 'svelte';
    import type { CollectionViewWithCount } from '$lib/api/lightly_studio_local';

    interface Props {
        breadcrumb: Snippet<[{ collection: CollectionViewWithCount }]>;
        children?: Snippet;
        [key: string]: unknown;
    }

    let { breadcrumb, children }: Props = $props();
</script>

{@render breadcrumb({ collection: { name: 'Root' } as CollectionViewWithCount })}
{@render children?.()}
