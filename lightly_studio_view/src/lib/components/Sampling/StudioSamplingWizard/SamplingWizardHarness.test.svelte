<script lang="ts">
    import { QueryClient, setQueryClientContext } from '@tanstack/svelte-query';
    import { untrack, type ComponentProps } from 'svelte';
    import StudioSamplingWizard from './StudioSamplingWizard.svelte';
    let {
        client,
        ...props
    }: ComponentProps<typeof StudioSamplingWizard> & { client: QueryClient } = $props();
    setQueryClientContext(untrack(() => client));
</script>

<StudioSamplingWizard {...props} />
