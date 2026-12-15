<script lang="ts">
    import type { Snippet } from 'svelte';
    import type { CollectionViewWithCount } from '$lib/api/lightly_studio_local';

    interface Props {
        children?: Snippet;
        /** Rendered like SampleDetailsPanel does, so page tests can check the breadcrumb. */
        breadcrumb?: Snippet<[{ collection: CollectionViewWithCount }]>;
        activityView?: string;
        [key: string]: unknown;
    }

    let { children, breadcrumb, activityView }: Props = $props();
</script>

{#if activityView}<p data-testid="activity-view">{activityView}</p>{/if}

{@render breadcrumb?.({ collection: { name: 'Root collection' } as CollectionViewWithCount })}
{@render children?.()}
