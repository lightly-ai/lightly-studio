<script lang="ts">
    import { QueryClient, setQueryClientContext } from '@tanstack/svelte-query';
    import Layout from './+layout.svelte';
    import type { LayoutLoadResult } from './+layout';

    interface Props {
        data: LayoutLoadResult;
    }

    setQueryClientContext(new QueryClient());
    let { data }: Props = $props();
</script>

<Layout {data}>
    {#snippet children()}
        <div data-testid="layout-test-child">workspace-child</div>
    {/snippet}
</Layout>
