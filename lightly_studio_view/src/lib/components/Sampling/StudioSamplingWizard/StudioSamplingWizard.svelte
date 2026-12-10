<script lang="ts">
    import X from '@lucide/svelte/icons/x';
    import { getErrorMessage } from '$lib/api/ApiError';
    import { Button } from '$lib/components/ui/button';
    import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
    import GoalSettings from './GoalSettings/GoalSettings.svelte';
    import type { PanelGoal } from '../samplingGoals';
    import SamplingActions from './SamplingActions/SamplingActions.svelte';
    import SamplingCountField from './SamplingCountField/SamplingCountField.svelte';
    import type { SamplingResult } from './samplingViewCounts';
    import { useSamplingPreview } from './useSamplingPreview';
    import { useSamplingRequest } from './useSamplingRequest.svelte';

    interface Props {
        collectionId: string;
        viewParams: ImagesInfiniteParams;
        onClose: () => void;
    }
    let { collectionId, viewParams, onClose }: Props = $props();
    let tagDraft = $state({ collectionId: '', name: '' });
    let goal = $state<PanelGoal>('diverse');
    let objectSource = $state<string>();
    let snapshot = $state.raw<SamplingResult>();
    const preview = useSamplingPreview(
        () => goal,
        (ids) => (snapshot = { ids, view: viewParams })
    );
    const result = $derived(snapshot?.view.collection_id === collectionId ? snapshot : undefined);
    const readInputs = useSamplingRequest(
        () => collectionId,
        () => viewParams,
        () => goal,
        () => objectSource
    );
    const { grid, available, count, editCount, request, direct, sources } = $derived(readInputs());
    const current = $derived(preview.variables?.signal === request.signal);
    const busy = $derived(current && preview.isPending);

    let actions = $state<SamplingActions>();
    const saveLocked = $derived(actions?.isSaveLocked() ?? false);
    function clearResult() {
        snapshot = undefined;
        actions?.clearSaveFeedback();
    }
    function requestPreview() {
        const { body, signal } = request;
        if (!body || busy || saveLocked) return;
        clearResult();
        preview.mutate({ path: { collection_id: collectionId }, body, signal });
    }
</script>

<section class="flex min-h-0 flex-col gap-4 overflow-y-auto p-4" aria-label="Sampling wizard">
    <header class="flex items-center justify-between">
        <h2 class="text-lg font-semibold">Sampling</h2>
        <Button variant="ghost" size="icon" aria-label="Close sampling wizard" onclick={onClose}>
            <X />
        </Button>
    </header>
    <GoalSettings
        bind:goal
        bind:objectSource
        {sources}
        disabled={saveLocked}
        onchange={clearResult}
    />
    <SamplingCountField
        {count}
        {available}
        isError={grid.isError}
        disabled={saveLocked}
        onchange={(value) => {
            editCount(value);
            snapshot = undefined;
        }}
    />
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
