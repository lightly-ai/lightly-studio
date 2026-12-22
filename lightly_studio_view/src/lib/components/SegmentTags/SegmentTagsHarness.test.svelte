<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import { QueryClient, QueryClientProvider } from '@tanstack/svelte-query';
    import SegmentTags from './SegmentTags.svelte';

    const props: ComponentProps<typeof SegmentTags> = $props();
    const client = new QueryClient();
</script>

<QueryClientProvider {client}>
    <SegmentTags {...props} />
</QueryClientProvider>
