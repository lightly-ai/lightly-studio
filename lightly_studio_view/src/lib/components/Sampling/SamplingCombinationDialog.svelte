<script lang="ts">
    import type { QueryStatus } from '@tanstack/svelte-query';
    import { page } from '$app/state';
    import Info from '@lucide/svelte/icons/info';
    import { get } from 'svelte/store';
    import { usePostHog } from '$lib/hooks';
    import AddStrategyButton from '$lib/components/Sampling/AddStrategyButton.svelte';
    import StrategyCard from '$lib/components/Sampling/StrategyCard/StrategyCard.svelte';
    import FieldTooltip from '$lib/components/FieldTooltip/FieldTooltip.svelte';
    import { Button } from '$lib/components';
    import * as Dialog from '$lib/components/ui/dialog';
    import { Input } from '$lib/components/ui/input';
    import { Label } from '$lib/components/ui/label';
    import { useSamplingDialog } from '$lib/hooks/useSamplingDialog/useSamplingDialog';
    import { useStrategyBuilder } from '$lib/hooks/useStrategyBuilder';
    import { useSamplingCombinationDialog } from './useSamplingCombinationDialog/useSamplingCombinationDialog';
    import { useStrategyOptions } from './useSamplingCombinationDialog/useStrategyOptions.svelte';
    import SampleCountInput from '$lib/components/Sampling/SampleCountInput/SampleCountInput.svelte';
    import { PreselectedTagField } from './PreselectedTagField';

    const collectionId = $derived(page.params.collection_id!);
    const isVideoCollection = $derived(
        page.data.collection?.sample_type === 'video' ||
            page.data.collection?.sample_type === 'video_frame'
    );
    const isSequenceCollection = $derived(page.data.collection?.sample_type === 'sequence');
    // Subpart diversity needs annotation crop embeddings, which are only generated for images.
    const lacksCropEmbeddings = $derived(isVideoCollection || isSequenceCollection);

    const { trackEvent } = usePostHog();
    const { isSamplingDialogOpen, openSamplingDialog, closeSamplingDialog } = useSamplingDialog();

    const {
        instances,
        addStrategy,
        duplicateStrategy,
        removeStrategy,
        resetStrategies,
        toggleExpand,
        updateParams
    } = useStrategyBuilder();

    const strategyOptions = useStrategyOptions(() => collectionId);
    const fields = strategyOptions.fields;
    function loadingProblem(status: QueryStatus, subject: string) {
        if (status === 'pending') return `Loading ${subject}…`;
        if (status === 'error') return `Could not load ${subject}.`;
    }
    const metadataProblem = $derived(loadingProblem(fields.metadataStatus, 'metadata fields'));
    const classesProblem = $derived(loadingProblem(fields.labelsStatus, 'annotation classes'));

    const {
        tags,
        nSamplesToSelect,
        availability,
        percentageToSelect,
        updateAbsolute,
        updatePercentage,
        selectionResultTagName,
        preselectedTagId,
        filteredSampleCount,
        noSamples,
        notEnoughSamples,
        sampleCountLabel,
        createButtonTooltip,
        isSubmitting,
        loadingMessage,
        handleFormSubmit
    } = useSamplingCombinationDialog({
        getCollectionId: () => collectionId,
        getIsVideoCollection: () => isVideoCollection,
        getIsSequenceCollection: () => isSequenceCollection,
        instances,
        onSubmitSuccess: resetStrategies
    });

    function handleOpenDialog() {
        openSamplingDialog({
            collection_id: collectionId,
            filtered_sample_count: get(filteredSampleCount)
        });
    }

    function handleCloseDialog() {
        closeSamplingDialog({
            collection_id: collectionId,
            strategy_count: $instances.length
        });
    }

    function handleMenuOpen() {
        trackEvent('add_strategy_menu_opened', {
            collection_id: collectionId,
            current_strategy_count: $instances.length
        });
    }

    function handleAddStrategy(type: Parameters<typeof addStrategy>[0]) {
        trackEvent('sampling_strategy_added', {
            collection_id: collectionId,
            strategy_type: type,
            strategy_count: $instances.length + 1
        });
        addStrategy(type);
    }

    function handleDuplicateStrategy(instanceId: string, instanceType: string) {
        trackEvent('sampling_strategy_duplicated', {
            collection_id: collectionId,
            strategy_type: instanceType,
            strategy_count: $instances.length + 1
        });
        duplicateStrategy(instanceId);
    }

    function handleRemoveStrategy(instanceId: string, instanceType: string) {
        trackEvent('sampling_strategy_removed', {
            collection_id: collectionId,
            strategy_type: instanceType,
            strategy_count: $instances.length - 1
        });
        removeStrategy(instanceId);
    }

    // TODO(Leonardo, 06/2026): Update once there are multiple embedding models - currently only one diversity
    // strategy is supported since all samples share a single embedding space.
    const hasDiversity = $derived($instances.some((i) => i.type === 'diversity'));
    const hasDeduplication = $derived($instances.some((i) => i.type === 'deduplication'));
    const hasSubpartDiversity = $derived($instances.some((i) => i.type === 'subpart_diversity'));
</script>

<Dialog.Root
    open={$isSamplingDialogOpen}
    onOpenChange={(open) => (open ? handleOpenDialog() : handleCloseDialog())}
>
    <Dialog.Portal>
        <Dialog.Overlay />
        <Dialog.Content class="border-border bg-background sm:max-w-[560px]">
            <form onsubmit={handleFormSubmit}>
                <Dialog.Header>
                    <Dialog.Title class="text-foreground">Create Sampling</Dialog.Title>
                    <Dialog.Description class="text-foreground">
                        Sample from the <strong class="font-semibold text-primary">
                            {$sampleCountLabel}
                        </strong> currently matching your filters.
                    </Dialog.Description>
                </Dialog.Header>

                <div class="max-h-[60vh] overflow-y-auto p-2 dark:[color-scheme:dark]">
                    <div class="grid gap-4 py-4">
                        <div class="w-full">
                            <AddStrategyButton
                                diversityDisabledReason={hasDiversity
                                    ? 'Only one diversity strategy can be added per selection.'
                                    : undefined}
                                deduplicationDisabledReason={hasDeduplication
                                    ? 'Only one deduplication strategy can be added per selection.'
                                    : undefined}
                                similarityDisabledReason={isVideoCollection
                                    ? 'Not available for video collections. Similarity selection requires image embeddings.'
                                    : $tags.length === 0
                                      ? 'No sample tags in this collection. Create a sample tag first to use as the similarity reference.'
                                      : undefined}
                                metadataWeightingDisabledReason={metadataProblem ??
                                    (!fields.hasMetadataFields
                                        ? 'No numeric metadata fields found. Index metadata on your samples to enable this strategy.'
                                        : undefined)}
                                classBalancingDisabledReason={isSequenceCollection
                                    ? 'Not available for sequence collections.'
                                    : (classesProblem ??
                                      (!fields.hasAnnotationLabels
                                          ? 'No annotation classes found. Add annotations to your samples to enable this strategy.'
                                          : undefined))}
                                metadataBalancingDisabledReason={metadataProblem ??
                                    (!fields.hasCategoricalMetadataFields
                                        ? 'No categorical metadata fields found. Index string or boolean metadata on your samples to enable this strategy.'
                                        : undefined)}
                                subpartDiversityDisabledReason={lacksCropEmbeddings
                                    ? 'Not available for video and sequence collections. Subpart diversity requires annotation crop embeddings, which are only generated for images.'
                                    : !fields.hasCroppableAnnotationSources
                                      ? 'No object detection or segmentation annotation sources found. Add object detection or segmentation annotations to enable this strategy.'
                                      : hasSubpartDiversity
                                        ? 'Only one subpart diversity strategy can be added per selection.'
                                        : undefined}
                                onAdd={handleAddStrategy}
                                onMenuOpen={handleMenuOpen}
                            />
                        </div>

                        {#if $instances.length > 0}
                            <div class="grid gap-3">
                                <Label class="text-foreground">Strategies</Label>
                                {#each $instances as instance (instance.id)}
                                    <StrategyCard
                                        {instance}
                                        tags={$tags}
                                        annotationLabels={fields.annotationLabels}
                                        annotationSourceOptions={fields.annotationSourceOptions}
                                        croppableAnnotationSourceOptions={fields.croppableAnnotationSourceOptions}
                                        metadataFieldNames={fields.metadataFieldNames}
                                        categoricalMetadataFieldNames={fields.categoricalMetadataFieldNames}
                                        metadataValuesByKey={strategyOptions.metadataValuesByKey}
                                        isDuplicateDisabled={instance.type === 'diversity' ||
                                            instance.type === 'deduplication' ||
                                            instance.type === 'subpart_diversity'}
                                        onRemove={() =>
                                            handleRemoveStrategy(instance.id, instance.type)}
                                        onDuplicate={() =>
                                            handleDuplicateStrategy(instance.id, instance.type)}
                                        onUpdate={(params) => updateParams(instance.id, params)}
                                        onToggleExpand={() => toggleExpand(instance.id)}
                                    />
                                {/each}
                                <span class="flex items-center gap-1 text-xs text-muted-foreground">
                                    <Info class="size-3 shrink-0" />
                                    The order of strategies does not affect the result.
                                </span>
                            </div>
                        {/if}

                        <div class="grid gap-2">
                            <div class="flex items-center gap-1.5">
                                <Label for="n-samples" class="text-foreground">
                                    Number of Samples
                                </Label>
                                <FieldTooltip
                                    content="Number of additional samples to select from the current filters. The result also includes all samples in the preselected tag."
                                />
                            </div>
                            <SampleCountInput
                                count={$nSamplesToSelect}
                                percentage={$percentageToSelect}
                                onCountChange={updateAbsolute}
                                onPercentageChange={$availability.count === null
                                    ? undefined
                                    : updatePercentage}
                            />
                        </div>

                        <div class="grid gap-2">
                            <div class="flex items-center gap-1.5">
                                <Label for="tag-name" class="text-foreground">Tag Name</Label>
                                <FieldTooltip
                                    content="A new sample tag will be created with this name to store the selection result."
                                />
                            </div>
                            <Input
                                id="tag-name"
                                type="text"
                                bind:value={$selectionResultTagName}
                                placeholder="Enter a tag for the sampled subset"
                                required
                                data-testid="sampling-dialog-tag-name-input"
                            />
                        </div>

                        <PreselectedTagField
                            tags={$tags}
                            status={$availability.status}
                            available={$notEnoughSamples ? null : $availability.count}
                            value={$preselectedTagId}
                            onValueChange={(value) => preselectedTagId.set(value)}
                        />

                        {#if $noSamples}
                            <p
                                class="text-sm text-destructive-text"
                                data-testid="sampling-dialog-no-samples-warning"
                            >
                                No samples match the current filters.
                            </p>
                        {/if}

                        {#if $notEnoughSamples}
                            <p
                                class="text-sm text-destructive-text"
                                data-testid="sampling-dialog-not-enough-samples-warning"
                            >
                                Only {$availability.count} samples are available, but
                                {$nSamplesToSelect} were requested.
                            </p>
                        {/if}
                    </div>
                </div>

                <Dialog.Footer class="mt-4">
                    <a
                        href="https://docs.lightly.ai/studio/workflows/sampling/"
                        target="_blank"
                        rel="noreferrer"
                        class="mr-auto self-center text-xs text-muted-foreground underline-offset-4 hover:underline"
                        data-testid="sampling-dialog-docs-link"
                    >
                        How do sampling combinations work?
                    </a>
                    <Button
                        variant="outline"
                        buttonProps={{
                            type: 'button',
                            onclick: handleCloseDialog,
                            disabled: $isSubmitting,
                            'data-testid': 'sampling-dialog-cancel'
                        }}
                    >
                        Cancel
                    </Button>
                    <Button
                        variant="default"
                        isPending={$isSubmitting}
                        disabledReason={$createButtonTooltip}
                        buttonProps={{
                            type: 'submit',
                            disabled:
                                $notEnoughSamples || $noSamples || $availability.count === null,
                            'data-testid': 'sampling-dialog-submit'
                        }}
                    >
                        {$isSubmitting ? $loadingMessage || 'Creating...' : 'Create Selection'}
                    </Button>
                </Dialog.Footer>
            </form>
        </Dialog.Content>
    </Dialog.Portal>
</Dialog.Root>
