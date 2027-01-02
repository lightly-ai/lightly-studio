<script lang="ts">
    import StrategyEditor from './StrategyEditor/StrategyEditor.svelte';
    import { page } from '$app/state';
    import { get } from 'svelte/store';
    import FieldTooltip from '#lib/components/FieldTooltip/FieldTooltip.svelte';
    import { Button } from '#lib/components/index.ts';
    import * as Dialog from '#lib/components/ui/dialog/index.ts';
    import { Input } from '#lib/components/ui/input/index.ts';
    import { Label } from '#lib/components/ui/label/index.ts';
    import { useSamplingDialog } from '#lib/hooks/useSamplingDialog/useSamplingDialog.ts';
    import { useStrategyBuilder } from '#lib/hooks/useStrategyBuilder/index.ts';
    import { useSamplingCombinationDialog } from './useSamplingCombinationDialog/useSamplingCombinationDialog';
    import SampleCountInput from '#lib/components/Sampling/SampleCountInput/SampleCountInput.svelte';
    import { PreselectedTagField } from './PreselectedTagField';

    const collectionId = $derived(page.params.collection_id!);
    const isVideoCollection = $derived(
        page.data.collection?.sample_type === 'video' ||
            page.data.collection?.sample_type === 'video_frame'
    );
    const isSequenceCollection = $derived(page.data.collection?.sample_type === 'sequence');
    const { isSamplingDialogOpen, openSamplingDialog, closeSamplingDialog } = useSamplingDialog();

    const builder = useStrategyBuilder();
    const { instances, resetStrategies } = builder;
    const {
        tagList,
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
                        <StrategyEditor
                            {collectionId}
                            {builder}
                            {tagList}
                            {isVideoCollection}
                            {isSequenceCollection}
                        />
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
