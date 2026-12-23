<script lang="ts">
    import { setQueryClientContext, type QueryClient } from '@tanstack/svelte-query';
    import { untrack } from 'svelte';
    import type { ImagesInfiniteParams } from '#lib/hooks/useImagesInfinite/index.ts';
    import { defaultPresetSettings, useSamplingRequest } from './useSamplingRequest.svelte';

    interface Props {
        client: QueryClient;
        viewParams: ImagesInfiniteParams;
        retained?: string;
    }

    const { client, viewParams, retained }: Props = $props();

    setQueryClientContext(untrack(() => client));
    const settings = $state({ ...defaultPresetSettings, retained: untrack(() => retained) });
    const read = useSamplingRequest(
        () => viewParams.collection_id,
        () => viewParams,
        settings
    );
    const inputs = $derived(read());
    export function current() {
        return inputs;
    }
</script>
