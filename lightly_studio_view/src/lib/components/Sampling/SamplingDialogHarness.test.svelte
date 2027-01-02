<script lang="ts">
    import { QueryClient, QueryClientProvider } from '@tanstack/svelte-query';
    import SamplingCombinationDialog from './SamplingCombinationDialog.svelte';

    let {
        client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    }: { client?: QueryClient } = $props();
</script>

<QueryClientProvider {client}>
    <SamplingCombinationDialog />
</QueryClientProvider>
