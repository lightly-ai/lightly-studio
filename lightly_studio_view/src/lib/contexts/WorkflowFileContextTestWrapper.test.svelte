<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import { QueryClient, QueryClientProvider } from '@tanstack/svelte-query';
    import WorkflowFileContextProbe from './WorkflowFileContextProbe.test.svelte';

    type Props = ComponentProps<typeof WorkflowFileContextProbe> & { client?: QueryClient };

    const {
        onContext,
        client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    }: Props = $props();
</script>

<QueryClientProvider {client}>
    <WorkflowFileContextProbe {onContext} />
</QueryClientProvider>
