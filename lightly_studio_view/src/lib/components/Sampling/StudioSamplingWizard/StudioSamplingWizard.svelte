<script lang="ts">
    import { getAbortSignal } from 'svelte';
    import X from '@lucide/svelte/icons/x';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import { getErrorMessage } from '$lib/api/ApiError';
    import { useSamplingPreview } from './useSamplingPreview';
    import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
    import { samplingScope } from './samplingScope';

    const DEFAULT_PREVIEW_COUNT = 8;

    interface Props {
        collectionId: string;
        available: number;
        viewParams: ImagesInfiniteParams;
        onClose: () => void;
    }
    let { collectionId, available, viewParams, onClose }: Props = $props();
    const preview = useSamplingPreview();
    let count: number | undefined = $derived(
        available > 0 ? Math.min(DEFAULT_PREVIEW_COUNT, available) : undefined
    );
    const scope = $derived(samplingScope(collectionId, viewParams));
    const request = $derived({ scope, count, signal: getAbortSignal() });
    const current = $derived(preview.variables?.signal === request.signal);
    const busy = $derived(current && preview.isPending);
    const valid = $derived(
        scope && count !== undefined && Number.isInteger(count) && count > 0 && count <= available
    );

    function requestPreview() {
        if (!scope || !count || !valid || busy) return;
        preview.mutate({
            path: { collection_id: collectionId },
            body: {
                ...scope,
                n_samples_to_select: count,
                strategies: [{ strategy_name: 'diversity' }]
            },
            signal: request.signal
        });
    }
</script>

<section class="flex flex-col gap-4 p-4" aria-label="Sampling wizard">
    <header class="flex items-center justify-between">
        <h2 class="text-lg font-semibold">Sampling</h2>
        <Button variant="ghost" size="icon" aria-label="Close sampling wizard" onclick={onClose}>
            <X />
        </Button>
    </header>
    <fieldset>
        <legend class="mb-1 text-sm font-medium">Goal</legend>
        <label class="flex items-center gap-2">
            <input type="radio" name="sampling-goal" checked /> Select a diverse subset
        </label>
    </fieldset>
    <label class="space-y-1 text-sm font-medium">
        Number of images
        <Input
            type="number"
            min="1"
            max={available}
            step="1"
            value={count ?? ''}
            oninput={(event) =>
                (count = event.currentTarget.value ? event.currentTarget.valueAsNumber : undefined)}
        />
    </label>
    <p class="text-sm text-muted-foreground">
        {available}
        {available === 1 ? 'image' : 'images'} in the current view.
    </p>
    <Button disabled={!valid || busy} onclick={requestPreview}>
        {busy ? 'Previewing…' : 'Preview'}
    </Button>
    {#if current && preview.isError}
        <p role="alert">{getErrorMessage(preview.error, 'Could not preview the selection.')}</p>
    {:else if current && preview.isSuccess}
        {#if preview.data.length}
            <p role="status">
                {preview.data.length}
                {preview.data.length === 1 ? 'image' : 'images'} selected in the grid.
            </p>
        {:else}
            <p role="alert">No images were selected. Check embedding coverage and try again.</p>
        {/if}
    {/if}
</section>
