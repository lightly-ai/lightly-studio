<script lang="ts">
    import { getImagePreviewOrder } from '#lib/contexts/ImagePreviewOrder.ts';
    import { untrack } from 'svelte';
    import { STRATEGY_LABELS } from '#lib/hooks/useStrategyBuilder/index.ts';
    import AdvancedButton from './WizardAdvanced/AdvancedButton.svelte';
    import X from '@lucide/svelte/icons/x';
    import { getErrorMessage } from '#lib/api/ApiError.ts';
    import { Button } from '#lib/components/ui/button/index.ts';
    import type { SamplingView } from './samplingScope';
    import SelectionExtension from './SelectionExtension/SelectionExtension.svelte';
    import ExampleTagField from './ExampleTagField/ExampleTagField.svelte';
    import { isMetadataGoal } from './MetadataGoalSettings/metadataGoals';
    import MetadataGoalSettings from './MetadataGoalSettings/MetadataGoalSettings.svelte';
    import GoalSettings from './GoalSettings/GoalSettings.svelte';
    import SamplingActions from './SamplingActions/SamplingActions.svelte';
    import SamplingCountField from './SamplingCountField/SamplingCountField.svelte';
    import type { SamplingResult } from './samplingViewCounts';
    import { useSamplingPreview } from './useSamplingPreview';
    import { defaultPresetSettings, useSamplingRequest } from './useSamplingRequest.svelte';

    interface Props {
        collectionId: string;
        viewParams: SamplingView;
        onClose: () => void;
    }
    let { collectionId, viewParams, onClose }: Props = $props();
    const sampleType = $derived(viewParams.mode === 'video' ? 'video' : 'image');
    let tagDraft = $state({ collectionId: '', name: '' });
    const settings = $state({ ...defaultPresetSettings });
    let snapshot = $state.raw<SamplingResult>();
    const result = $derived(snapshot?.view.collection_id === collectionId ? snapshot : undefined);
    const previewOrder = getImagePreviewOrder();
    $effect(() => {
        if (!previewOrder || !result || result.view.mode === 'video') return;
        previewOrder.preview.set({ collectionId, ids: result.ids });
        return () => {
            previewOrder.preview.set(undefined);
        };
    });
    const readInputs = useSamplingRequest(
        () => collectionId,
        () => viewParams,
        settings
    );
    const inputs = $derived(readInputs());
    const request = $derived(inputs.request);
    let pendingPreview = $state.raw<{ signal: AbortSignal; publish: () => string[] }>();
    function publishPreview(publish: () => string[]) {
        snapshot = { ids: publish(), view: viewParams };
    }
    const preview = useSamplingPreview(
        () => inputs.goal,
        (signal, publish) => {
            if (signal !== request.signal) return;
            if (request.body) publishPreview(publish);
            else pendingPreview = { signal, publish };
        }
    );
    const current = $derived(preview.variables?.signal === request.signal);
    const busy = $derived(current && preview.isPending);

    $effect(() => {
        const pending = pendingPreview;
        if (!pending) return;
        if (pending.signal === request.signal) {
            if (!request.body) return;
            untrack(() => publishPreview(pending.publish));
        }
        pendingPreview = undefined;
    });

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

<section
    class="flex min-h-0 flex-col overflow-hidden rounded-panel bg-card"
    aria-label="Sampling wizard"
>
    <header
        class="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3"
    >
        <h2 class="text-base font-semibold">Sampling</h2>
        <div class="flex items-center gap-1">
            <AdvancedButton
                {sampleType}
                {collectionId}
                disabled={saveLocked}
                initial={inputs.instances}
                tagList={inputs.extension.tagList}
                available={inputs.extension.available}
                draftProblem={inputs.draftProblem}
                onapply={(strategies) => {
                    inputs.applyCombination(strategies);
                    clearResult();
                }}
            />
            <Button variant="ghost" size="xs" aria-label="Close sampling wizard" onclick={onClose}>
                <X />
            </Button>
        </div>
    </header>
    <div class="scrollbar-thin flex min-h-0 flex-col gap-4 overflow-y-auto p-4">
        <GoalSettings
            {sampleType}
            custom={!!inputs.custom}
            bind:goal={() => settings.goal, inputs.changeGoal}
            bind:minimumDistance={settings.minimumDistance}
            bind:objectSource={settings.objectSource}
            unavailable={inputs.metadata.unavailable}
            sources={inputs.sources}
            disabled={saveLocked}
            onchange={clearResult}
        />
        {#if inputs.custom}
            <ul class="text-sm">
                {#each inputs.custom as strategy (strategy.id)}
                    <li class="flex justify-between">
                        <span>{STRATEGY_LABELS[strategy.type]}</span><span>
                            Strength {strategy.params.strength}
                        </span>
                    </li>
                {/each}
            </ul>
            {#if inputs.problem}
                <p role="alert">{inputs.problem}</p>
                {#if inputs.retry}<Button variant="outline" onclick={inputs.retry}>
                        Retry
                    </Button>{/if}
            {/if}
        {:else if settings.goal === 'similar'}
            <ExampleTagField
                {sampleType}
                examples={inputs.examples}
                disabled={saveLocked}
                onchange={(value) => {
                    settings.exampleTagId = value;
                    clearResult();
                }}
            />
        {:else if isMetadataGoal(settings.goal)}
            <MetadataGoalSettings
                goal={settings.goal}
                {settings}
                items={inputs.metadata.choices[settings.goal]}
                reason={inputs.numericCoverage.reason ?? inputs.metadata.unavailable[settings.goal]}
                onretry={inputs.numericCoverage.retry}
                disabled={saveLocked}
                onchange={(patch) => {
                    Object.assign(settings, patch);
                    clearResult();
                }}
            />
        {/if}
        <SelectionExtension
            {sampleType}
            extension={inputs.extension}
            disabled={saveLocked}
            onchange={(tag) => {
                settings.retained = tag;
                clearResult();
            }}
        />
        <SamplingCountField
            {sampleType}
            checkingTag={inputs.extension.availability.status === 'loading'}
            additional={inputs.extension.value !== undefined && !inputs.isMaximum
                ? (inputs.extension.remaining ?? null)
                : undefined}
            isMaximum={inputs.isMaximum}
            {...inputs.field}
            disabled={saveLocked}
            onchange={(value) => {
                inputs.editCount(value);
                clearResult();
            }}
        />
        {#if current && preview.isError}
            <p role="alert">{getErrorMessage(preview.error, 'Could not preview the selection.')}</p>
        {:else if current && preview.isSuccess && !preview.data.length}
            <p role="alert">
                No {sampleType}s were selected. Check embedding coverage and try again.
            </p>
        {/if}
        {#key result ?? viewParams.collection_id}
            <SamplingActions
                bind:this={actions}
                bind:name={
                    () => (tagDraft.collectionId === collectionId ? tagDraft.name : ''),
                    (name) => (tagDraft = { collectionId, name })
                }
                direct={inputs.direct}
                countField={{
                    count: inputs.field.count,
                    extending: inputs.extension.value !== undefined,
                    isMaximum: inputs.isMaximum
                }}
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
    </div>
</section>
