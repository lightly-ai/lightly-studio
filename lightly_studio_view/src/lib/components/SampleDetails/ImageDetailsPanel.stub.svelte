<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import type { CollectionViewWithCount } from '$lib/api/lightly_studio_local';
    import type SampleDetailsPanel from './SampleDetailsPanel.svelte';

    type Props = Pick<ComponentProps<typeof SampleDetailsPanel>, 'breadcrumb' | 'children'>;

    let { breadcrumb, children }: Props = $props();
</script>

{@render breadcrumb({ collection: { name: 'Root' } as CollectionViewWithCount })}
{@render children?.()}
