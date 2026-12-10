<script lang="ts">
    import X from '@lucide/svelte/icons/x';
    import { Button } from '$lib/components/ui/button';
    import { Input } from '$lib/components/ui/input';
    import { getErrorMessage } from '$lib/api/ApiError';
    import SamplingActions from './SamplingActions/SamplingActions.svelte';
    import { useSamplingPreview } from './useSamplingPreview';
    import type { SamplingResult } from './samplingViewCounts';
    import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
    import { useSamplingRequest } from './useSamplingRequest.svelte';

    interface Props {
        collectionId: string;
        viewParams: ImagesInfiniteParams;
        onClose: () => void;
    }
    let { collectionId, viewParams, onClose }: Props = $props();
    let tagDraft = $state({ collectionId: '', name: '' });
    let snapshot = $state.raw<SamplingResult>();
    const preview = useSamplingPreview((ids) => (snapshot = { ids, view: viewParams }));
    const result = $derived(snapshot?.view.collection_id === collectionId ? snapshot : undefined);
    const readInputs = useSamplingRequest(
        () => collectionId,
        () => viewParams
    );
    const { grid, available, count, editCount, request, direct } = $derived(readInputs());
    const current = $derived(preview.variables?.signal === request.signal);
    const busy = $derived(current && preview.isPending);

    let actions = $state<SamplingActions>();
    const saveLocked = $derived(actions?.isSaveLocked() ?? false);
    function requestPreview() {
        const { body, signal } = request;
        if (!body || busy || saveLocked) return;
        actions?.clearSaveFeedback();
        snapshot = undefined;
        preview.mutate({ path: { collection_id: collectionId }, body, signal });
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
            disabled={saveLocked}
            value={count ?? ''}
            oninput={({ currentTarget: input }) => {
                editCount(input.value ? input.valueAsNumber : undefined);
                snapshot = undefined;
            }}
        />
    </label>
    <p class="text-sm text-muted-foreground">
        {#if available === undefined}
            {grid.isError ? 'Could not load the current view.' : 'Waiting for the current view…'}
        {:else}
            {available} {available === 1 ? 'image' : 'images'} in the current view.
        {/if}
    </p>
    {#if current && preview.isError}
        <p role="alert">{getErrorMessage(preview.error, 'Could not preview the selection.')}</p>
    {:else if current && preview.isSuccess && !preview.data.length}
        <p role="alert">No images were selected. Check embedding coverage and try again.</p>
    {/if}
    {#key result ?? viewParams.collection_id}
        <SamplingActions
            bind:this={actions}
            bind:name={
                () => (tagDraft.collectionId === collectionId ? tagDraft.name : ''),
                (name) => (tagDraft = { collectionId, name })
            }
            {direct}
            {result}
            {viewParams}
            preview={{
                run: requestPreview,
                reset: preview.reset,
                disabled: !request.body || busy,
                busy
            }}
        />
    {/key}
</section>
