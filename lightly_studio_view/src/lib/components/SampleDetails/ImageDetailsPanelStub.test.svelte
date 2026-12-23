<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import type { CollectionViewWithCount } from '#lib/api/lightly_studio_local/index.ts';
    import type SampleDetailsPanel from './SampleDetailsPanel.svelte';

    type Props = Pick<
        ComponentProps<typeof SampleDetailsPanel>,
        'breadcrumb' | 'children' | 'headerActions' | 'notice' | 'sidePanelHeader'
    >;

    let { breadcrumb, children, headerActions, notice, sidePanelHeader }: Props = $props();
</script>

{@render breadcrumb({ collection: { name: 'Root' } as CollectionViewWithCount })}
{@render notice?.()}
{@render children?.()}
{@render sidePanelHeader?.()}
{@render headerActions?.()}
