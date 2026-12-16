<script lang="ts">
    import { QueryClient, setQueryClientContext } from '@tanstack/svelte-query';
    import { untrack, type ComponentProps } from 'svelte';
    import StudioSamplingWizard from './StudioSamplingWizard.svelte';
    import {
        provideImagePreviewOrder,
        type ImagePreviewOrder
    } from '$lib/contexts/ImagePreviewOrder.svelte';
    let {
        client,
        onPreviewOrder,
        ...props
    }: ComponentProps<typeof StudioSamplingWizard> & {
        client: QueryClient;
        onPreviewOrder?: (order: ImagePreviewOrder) => void;
    } = $props();
    setQueryClientContext(untrack(() => client));
    untrack(() => onPreviewOrder?.(provideImagePreviewOrder()));
</script>

<StudioSamplingWizard {...props} />
