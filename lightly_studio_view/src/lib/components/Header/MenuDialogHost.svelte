<script lang="ts">
    import { onDestroy } from 'svelte';
    import { useAutoLabelDialog } from '$lib/components/AutoLabel/useAutoLabelDialog';
    import { useAutoLabelJob } from '$lib/components/AutoLabel/useAutoLabelJob';
    import { useDatasetSplitDialog } from '$lib/components/DatasetSplit/useDatasetSplitDialog';
    import type { CollectionView } from '$lib/api/lightly_studio_local';
    import { useClassifiersMenu } from '$lib/hooks/useClassifiers/useClassifiersMenu';
    import { useExportDialog } from '$lib/hooks/useExportDialog/useExportDialog';
    import { useOperatorsDialog } from '$lib/hooks/useOperatorsDialog/useOperatorsDialog';
    import { useSamplingDialog } from '$lib/hooks/useSamplingDialog/useSamplingDialog';
    import { useSettingsDialog } from '$lib/hooks/useSettingsDialog/useSettingsDialog';

    let {
        isImages = false,
        isVideos = false,
        isPointClouds = false,
        hasEmbeddings = false,
        collection
    } = $props<{
        isImages?: boolean;
        isVideos?: boolean;
        isPointClouds?: boolean;
        hasEmbeddings?: boolean;
        collection: CollectionView;
    }>();

    const hasClassifier = $derived(isImages && hasEmbeddings);
    const hasSelection = $derived(isImages || isVideos);
    const hasSampling = $derived(hasSelection || isPointClouds);
    const isImageCollection = $derived(collection.sample_type == 'image');
    const isVideoCollection = $derived(
        collection.sample_type == 'video' || collection.sample_type == 'video_frame'
    );

    const isSequenceCollection = $derived(collection.sample_type == 'sequence');

    const { isDialogOpen: isClassifiersDialogOpen } = useClassifiersMenu();
    const { datasetSplitCollectionId, closeDatasetSplitDialog } = useDatasetSplitDialog();
    const { autoLabelCollectionId, closeAutoLabelDialog } = useAutoLabelDialog();
    const { activeJob: activeAutoLabelJob, clearActiveJob: clearAutoLabelJob } = useAutoLabelJob();
    const autoLabelSampleType = $derived(
        collection.sample_type === 'image' || collection.sample_type === 'video_frame'
            ? collection.sample_type
            : null
    );
    const { isSamplingDialogOpen } = useSamplingDialog();
    const { isExportDialogOpen } = useExportDialog();
    const { isOperatorsDialogOpen } = useOperatorsDialog();
    const { isSettingsDialogOpen } = useSettingsDialog();

    $effect(() => {
        if (!hasSelection || $datasetSplitCollectionId !== collection.collection_id) {
            closeDatasetSplitDialog();
        }
    });
    onDestroy(closeDatasetSplitDialog);
    onDestroy(closeAutoLabelDialog);

    let hasClassifierFlowLoaded = $state(false);
    let hasOperatorsMenuLoaded = $state(false);

    $effect(() => {
        if ($isClassifiersDialogOpen) hasClassifierFlowLoaded = true;
        if ($isOperatorsDialogOpen) hasOperatorsMenuLoaded = true;
    });
</script>

<!-- These menus own subsequent dialog state, so keep them mounted after their first open. -->
{#if hasClassifier && hasClassifierFlowLoaded}
    {#await import('$lib/components/FewShotClassifier/ClassifiersMenu.svelte') then { default: ClassifiersMenu }}
        <ClassifiersMenu />
    {/await}
{/if}

{#if hasSampling && $isSamplingDialogOpen}
    {#await import('$lib/components/Sampling/SamplingCombinationDialog.svelte') then { default: SamplingCombinationDialog }}
        <SamplingCombinationDialog />
    {/await}
{/if}

{#if (isImageCollection || isVideoCollection || isSequenceCollection) && $isExportDialogOpen}
    {#await import('$lib/components/ExportSamples/ExportSamples.svelte') then { default: ExportSamples }}
        <ExportSamples />
    {/await}
{/if}

{#if hasOperatorsMenuLoaded}
    {#await import('$lib/components/Operator/OperatorsMenu.svelte') then { default: OperatorsMenu }}
        <OperatorsMenu />
    {/await}
{/if}

{#if $isSettingsDialogOpen}
    {#await import('$lib/components/Settings/SettingsDialog.svelte') then { default: SettingsDialog }}
        <SettingsDialog />
    {/await}
{/if}

{#if hasSelection && $datasetSplitCollectionId === collection.collection_id && (collection.sample_type === 'image' || collection.sample_type === 'video')}
    {#await import('$lib/components/DatasetSplit/ConnectedDatasetSplitDialog/ConnectedDatasetSplitDialog.svelte') then { default: ConnectedDatasetSplitDialog }}
        <ConnectedDatasetSplitDialog
            collectionId={collection.collection_id}
            sampleType={collection.sample_type}
            onClose={closeDatasetSplitDialog}
        />
    {/await}
{/if}

{#if autoLabelSampleType && $autoLabelCollectionId === collection.collection_id}
    {#await import('$lib/components/AutoLabel/ConnectedAutoLabelDialog/ConnectedAutoLabelDialog.svelte') then { default: ConnectedAutoLabelDialog }}
        <ConnectedAutoLabelDialog
            collectionId={collection.collection_id}
            sampleType={autoLabelSampleType}
            onClose={closeAutoLabelDialog}
        />
    {/await}
{/if}

{#if $activeAutoLabelJob}
    {#await import('$lib/components/AutoLabel/AutoLabelProgressCard/AutoLabelProgressCard.svelte') then { default: AutoLabelProgressCard }}
        {#key $activeAutoLabelJob.jobId}
            <AutoLabelProgressCard job={$activeAutoLabelJob} onDone={clearAutoLabelJob} />
        {/key}
    {/await}
{/if}
