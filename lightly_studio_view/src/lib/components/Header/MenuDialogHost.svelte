<script lang="ts">
    import { onDestroy } from 'svelte';
    import { useDatasetSplitDialog } from '#lib/components/DatasetSplit/useDatasetSplitDialog/index.ts';
    import type { CollectionView } from '#lib/api/lightly_studio_local/index.ts';
    import { useClassifiersMenu } from '#lib/hooks/useClassifiers/useClassifiersMenu.ts';
    import { useExportDialog } from '#lib/hooks/useExportDialog/useExportDialog.ts';
    import { useOperatorsDialog } from '#lib/hooks/useOperatorsDialog/useOperatorsDialog.ts';
    import { useSamplingDialog } from '#lib/hooks/useSamplingDialog/useSamplingDialog.ts';
    import { useSettingsDialog } from '#lib/hooks/useSettingsDialog/useSettingsDialog.ts';

    let {
        isImages = false,
        isVideos = false,
        isPointClouds = false,
        hasEmbeddings = false,
        collection
    }: {
        isImages?: boolean;
        isVideos?: boolean;
        isPointClouds?: boolean;
        hasEmbeddings?: boolean;
        collection: CollectionView;
    } = $props();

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

    let hasClassifierFlowLoaded = $state(false);
    let hasOperatorsMenuLoaded = $state(false);

    $effect(() => {
        if ($isClassifiersDialogOpen) hasClassifierFlowLoaded = true;
        if ($isOperatorsDialogOpen) hasOperatorsMenuLoaded = true;
    });
</script>

<!-- These menus own subsequent dialog state, so keep them mounted after their first open. -->
{#if hasClassifier && hasClassifierFlowLoaded}
    {#await import('#lib/components/FewShotClassifier/ClassifiersMenu.svelte') then { default: ClassifiersMenu }}
        <ClassifiersMenu />
    {/await}
{/if}

{#if hasSampling && $isSamplingDialogOpen}
    {#await import('#lib/components/Sampling/SamplingCombinationDialog.svelte') then { default: SamplingCombinationDialog }}
        <SamplingCombinationDialog />
    {/await}
{/if}

{#if (isImageCollection || isVideoCollection || isSequenceCollection) && $isExportDialogOpen}
    {#await import('#lib/components/ExportSamples/ExportSamples.svelte') then { default: ExportSamples }}
        <ExportSamples />
    {/await}
{/if}

{#if hasOperatorsMenuLoaded}
    {#await import('#lib/components/Operator/OperatorsMenu.svelte') then { default: OperatorsMenu }}
        <OperatorsMenu />
    {/await}
{/if}

{#if $isSettingsDialogOpen}
    {#await import('#lib/components/Settings/SettingsDialog.svelte') then { default: SettingsDialog }}
        <SettingsDialog />
    {/await}
{/if}

{#if hasSelection && $datasetSplitCollectionId === collection.collection_id && (collection.sample_type === 'image' || collection.sample_type === 'video')}
    {#await import('#lib/components/DatasetSplit/ConnectedDatasetSplitDialog/ConnectedDatasetSplitDialog.svelte') then { default: ConnectedDatasetSplitDialog }}
        <ConnectedDatasetSplitDialog
            collectionId={collection.collection_id}
            sampleType={collection.sample_type}
            onClose={closeDatasetSplitDialog}
        />
    {/await}
{/if}
