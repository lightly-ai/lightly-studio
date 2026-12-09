<script lang="ts">
    import { QueryClient, setQueryClientContext } from '@tanstack/svelte-query';
    import type { ComponentProps } from 'svelte';
    import StudioSamplingWizard from './StudioSamplingWizard.svelte';
    let props: ComponentProps<typeof StudioSamplingWizard> = $props();
    setQueryClientContext(new QueryClient());
</script>

<StudioSamplingWizard {...props} />
