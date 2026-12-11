<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import type { CollectionViewWithCount } from '$lib/api/lightly_studio_local';
    import type SampleDetailsPanel from './SampleDetailsPanel.svelte';

    type Props = Pick<
        ComponentProps<typeof SampleDetailsPanel>,
        'breadcrumb' | 'children' | 'sidePanelHeader'
    >;

    let { breadcrumb, children, sidePanelHeader }: Props = $props();
</script>

{@render breadcrumb({ collection: { name: 'Root' } as CollectionViewWithCount })}
{@render children?.()}
{@render sidePanelHeader?.()}
