<script lang="ts">
    import { getAbortSignal } from 'svelte';
    import X from '@lucide/svelte/icons/x';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import { previewSampling } from '$lib/api/lightly_studio_local';
    import { getErrorMessage } from '$lib/api/ApiError';
    import { useGlobalStorage, usePostHog } from '$lib/hooks';
    import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite/useImagesInfinite';
    import { samplingScope } from './samplingScope';

    interface Props {
        collectionId: string;
        available: number;
        viewParams: ImagesInfiniteParams;
        onClose: () => void;
    }
    let { collectionId, available, viewParams, onClose }: Props = $props();
    const { clearSelectAllSnapshot, setAllSelectedSampleIds } = useGlobalStorage();
    const { trackEvent } = usePostHog();
    let count: number | undefined = $derived(available > 0 ? Math.min(8, available) : undefined);
    const scope = $derived(samplingScope(collectionId, viewParams));
    const request = $derived({ scope, count, signal: getAbortSignal() });
    let pending = $state.raw<AbortSignal>();
    let feedback = $state.raw<{ signal: AbortSignal; message: string; failed?: boolean }>();
    const busy = $derived(pending === request.signal);
    const valid = $derived(
        scope && count !== undefined && Number.isInteger(count) && count > 0 && count <= available
    );

    async function preview() {
        if (!valid || busy || !count) return;
        const { signal } = request;
        pending = signal;
        feedback = undefined;
        try {
            const { data: ids } = await previewSampling({
                path: { collection_id: collectionId },
                body: {
                    ...scope,
                    n_samples_to_select: count,
                    strategies: [{ strategy_name: 'diversity' }]
                },
                signal,
                throwOnError: true
            });
            if (signal.aborted) return;
            if (!ids.length)
                throw new Error('No images were selected. Check embedding coverage and try again.');
            clearSelectAllSnapshot(collectionId);
            setAllSelectedSampleIds(collectionId, new Set(ids));
            trackEvent('sampling_preview_created', {
                collection_id: collectionId,
                goal: 'diverse',
                scope: 'current_view',
                sample_count: ids.length
            });
            feedback = {
                signal,
                message: `${ids.length} ${ids.length === 1 ? 'image' : 'images'} selected in the grid.`
            };
        } catch (error) {
            if (!signal.aborted)
                feedback = {
                    signal,
                    failed: true,
                    message: getErrorMessage(error, 'Could not preview the selection.')
                };
        } finally {
            if (pending === signal) pending = undefined;
        }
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
    <Button disabled={!valid || busy} onclick={preview}>{busy ? 'Previewing…' : 'Preview'}</Button>
    {#if feedback?.signal === request.signal}
        <p role={feedback.failed ? 'alert' : 'status'}>{feedback.message}</p>
    {/if}
</section>
