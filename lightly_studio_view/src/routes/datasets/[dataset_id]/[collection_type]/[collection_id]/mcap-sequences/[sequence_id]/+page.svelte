<script lang="ts">
    import type { PageData } from './$types';
    import { goto } from '$app/navigation';
    import { page } from '$app/state';
    import { useMcapSequenceSummary } from '#lib/hooks/index.ts';
    import { LayoutCard } from '#lib/components/index.ts';
    import PointCloudLabelingWorkspace from '#lib/components/PointCloudLabelingWorkspace/PointCloudLabelingWorkspace.svelte';
    import { useSequenceHashState } from './useSequenceHashState.svelte';
    import { routeHelpers } from '#lib/routes.ts';
    import { useAdjacentMcapSequences } from '#lib/hooks/useAdjacentMcapSequences/useAdjacentMcapSequences.ts';
    import { ExtensionSlot, type NavigationHrefs } from '#lib/extensions/index.ts';

    const { data }: { data: PageData } = $props();
    const {
        datasetId,
        annotationSourceCollectionId,
        collectionId,
        collectionName,
        collectionType,
        sequenceId
    } = $derived(data);
    const hashState = useSequenceHashState({ getSequenceId: () => sequenceId });
    // The workspace loads the same summary, so this query is deduplicated by TanStack.
    const { summary } = useMcapSequenceSummary({
        getDatasetId: () => datasetId,
        getSequenceId: () => sequenceId
    });
    const sourcePath = $derived([
        {
            label: 'Home',
            // The dataset_id URL slot is the root collection id, so the home crumb points the
            // collection id back at it. Using the dataset entity id here links to a collection
            // that does not exist and the collection layout load throws.
            href: routeHelpers.toCollectionHome(
                page.params.dataset_id!,
                collectionType,
                page.params.dataset_id!
            )
        },
        {
            label: collectionName,
            href: routeHelpers.toCollectionHome(
                page.params.dataset_id!,
                collectionType,
                collectionId
            )
        },
        {
            label: 'Point clouds',
            href: routeHelpers.toMcapSequences(
                page.params.dataset_id!,
                collectionType,
                collectionId
            )
        },
        { label: summary.data?.file_name ?? `Point cloud ${sequenceId}` }
    ]);

    // Neighbours in the sequences grid order of the SEQUENCE collection.
    const { query: adjacentSequencesQuery } = useAdjacentMcapSequences(() => ({
        sampleId: sequenceId,
        collectionId
    }));
    const previousSequenceId = $derived(adjacentSequencesQuery.data?.previous_sample_id);
    const nextSequenceId = $derived(adjacentSequencesQuery.data?.next_sample_id);

    // Opens on the first tick: the tick hash of the current sequence is not carried over.
    const toSequenceHref = (targetSequenceId: string) =>
        routeHelpers.toPointCloudLabeling({
            datasetId: page.params.dataset_id!,
            collectionType,
            collectionId,
            sequenceId: targetSequenceId
        });
    const sequencesGridHrefs = $derived({
        previousHref: previousSequenceId ? toSequenceHref(previousSequenceId) : null,
        nextHref: nextSequenceId ? toSequenceHref(nextSequenceId) : null
    });

    // Without a callback, the timeline disables its button.
    const toNavigationCallback = (href: string | null) =>
        href ? () => void goto(href) : undefined;
</script>

<div class="flex h-full min-h-0 w-full flex-1 px-4 pb-4" data-testid="point-cloud-labeling-route">
    <LayoutCard className="min-h-0 overflow-hidden px-4 py-2">
        <ExtensionSlot
            name="sample.details.navigation"
            props={{ sampleId: sequenceId, toSampleHref: toSequenceHref }}
        >
            {#snippet children(hrefs?: NavigationHrefs)}
                {@const targets = hrefs ?? sequencesGridHrefs}
                <PointCloudLabelingWorkspace
                    {datasetId}
                    {annotationSourceCollectionId}
                    {sequenceId}
                    {sourcePath}
                    toSampleHref={toSequenceHref}
                    tickNumber={hashState.tick}
                    openCamera={hashState.openCamera}
                    onOpenCameraChange={hashState.setOpenCamera}
                    onTickChange={hashState.setTick}
                    onPreviousSequence={toNavigationCallback(targets.previousHref)}
                    onNextSequence={toNavigationCallback(targets.nextHref)}
                />
            {/snippet}
        </ExtensionSlot>
    </LayoutCard>
</div>
