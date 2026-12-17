<script lang="ts">
    import type { PageData } from './$types';
    import { page } from '$app/state';
    import { get } from 'svelte/store';
    import { McapSequencesGrid } from '$lib/components/McapSequencesGrid';
    import {
        useAnnotationLabels,
        useGlobalStorage,
        useMcapSequenceFilters,
        useMcapSequencesInfinite,
        useSelectedAnnotationsFilter
    } from '$lib/hooks';
    import { useTags } from '$lib/hooks/useTags/useTags';
    import { goto } from '$app/navigation';
    import { routeHelpers } from '$lib/routes';
    import {
        datasetNavOptions,
        toWorkflowSampleURL
    } from '$lib/components/Workflow/datasetNavigation';
    import { selectRangeByAnchor } from '$lib/utils/selectRangeByAnchor';
    import { useWorkflowGridFilter } from '$lib/hooks/useWorkflowGridFilter/useWorkflowGridFilter.svelte';
    import { useWorkflowStatusFilter } from '$lib/hooks/useWorkflowStatusFilter/useWorkflowStatusFilter';
    import { selectCollectionLabelIds } from './selectCollectionLabelIds';

    // The page layout provides data, but this route loads its own sequence data.
    // eslint-disable-next-line @typescript-eslint/no-unused-vars
    const { data: _data }: { data: PageData } = $props();
    const datasetId = $derived(page.params.dataset_id!);
    const collectionId = $derived(page.params.collection_id!);
    const collectionType = $derived(page.params.collection_type!);

    const { textEmbedding, getSelectedSampleIds, toggleSampleSelection, setfilteredSampleCount } =
        useGlobalStorage();
    const {
        mcapSequenceFilter,
        setCollectionId,
        updateAnnotationLabelIds,
        updateTagIds,
        updateWorkflowStates
    } = useMcapSequenceFilters();
    const { tagsSelected } = $derived.by(() => useTags({ collection_id: collectionId }));
    const { selectedAnnotationFilterIdsArray } = useSelectedAnnotationsFilter();
    const annotationLabels = useAnnotationLabels(() => ({ collectionId }));

    const workflowGrid = useWorkflowGridFilter(() => collectionId);
    const { selectedWorkflowStates } = $derived(useWorkflowStatusFilter(collectionId));
    const workflowStates = $derived(workflowGrid.statesToFilter($selectedWorkflowStates));

    $effect(() => {
        setCollectionId(collectionId);
        updateTagIds(Array.from($tagsSelected));
        updateWorkflowStates(workflowStates);
        updateAnnotationLabelIds(
            selectCollectionLabelIds({
                selectedLabelIds: $selectedAnnotationFilterIdsArray,
                collectionLabelIds: annotationLabels.data?.flatMap(
                    (label) => label.annotation_label_id ?? []
                )
            })
        );
    });

    const {
        data: sequenceData,
        query,
        loadMore,
        totalCount
    } = useMcapSequencesInfinite(() => ({
        collection_id: collectionId,
        filter: $mcapSequenceFilter,
        text_embedding: $textEmbedding?.embedding
    }));

    $effect(() => {
        setfilteredSampleCount($totalCount);
    });

    $effect(() => workflowGrid.onGridRefetching(query.isRefetching));

    const sequences = $derived(
        $sequenceData.map((sequence) => ({
            sampleId: sequence.sample_id,
            fileName: sequence.file_name,
            sampleCount: sequence.sample_count,
            sequenceFrame: sequence.sequence_frame ?? null,
            similarityScore: sequence.similarity_score ?? null,
            workflowState: sequence.workflow?.state ?? null
        }))
    );
    const selectedSampleIds = $derived(getSelectedSampleIds(collectionId));
    let selectionAnchorSampleId = $state<string | null>(null);
    const isLoading = $derived(query.isPending && sequences.length === 0);
    const isEmpty = $derived(query.isSuccess && sequences.length === 0);
    const isError = $derived(query.isError);
    const hasNextPage = $derived(query.hasNextPage ?? false);
    const isFetchingNextPage = $derived(query.isFetchingNextPage);

    const handleSequenceSelect = (sampleId: string, index: number, shiftKey: boolean) => {
        selectionAnchorSampleId = selectRangeByAnchor({
            sampleIdsInOrder: sequences.map((sequence) => sequence.sampleId),
            selectedSampleIds: get(getSelectedSampleIds(collectionId)),
            clickedSampleId: sampleId,
            clickedIndex: index,
            shiftKey,
            anchorSampleId: selectionAnchorSampleId,
            onSelectSample: (selectedSampleId) =>
                toggleSampleSelection(selectedSampleId, collectionId)
        });
    };

    // An MCAP component's sample is its sequence, so the sample id doubles as the sequence id.
    // The dataset slot carries a collection id (what the collection layout resolves the hierarchy
    // by); the labeling page derives the real dataset id from the loaded collection. A batched
    // sequence opens in workflow mode and steps in grid order.
    const handleSequenceOpen = (sampleId: string) => {
        const workflow = $sequenceData.find(
            (sequence) => sequence.sample_id === sampleId
        )?.workflow;
        void goto(
            toWorkflowSampleURL(
                routeHelpers.toPointCloudLabeling({
                    datasetId,
                    collectionType,
                    collectionId,
                    sequenceId: sampleId
                }),
                workflow
            ),
            datasetNavOptions
        );
    };
</script>

<McapSequencesGrid
    {collectionId}
    {sequences}
    selectedSampleIds={$selectedSampleIds}
    {isLoading}
    {isEmpty}
    {isError}
    {hasNextPage}
    {isFetchingNextPage}
    scrollResetKey={JSON.stringify($mcapSequenceFilter) + ($textEmbedding?.queryText ?? '')}
    onLoadMore={loadMore}
    onSequenceSelect={handleSequenceSelect}
    onSequenceOpen={handleSequenceOpen}
/>
