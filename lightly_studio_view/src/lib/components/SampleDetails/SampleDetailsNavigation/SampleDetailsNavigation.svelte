<script lang="ts">
    import { page } from '$app/state';
    import { goto, preloadData } from '$app/navigation';
    import { routeHelpers } from '$lib/routes';
    import SteppingNavigation from '$lib/components/SteppingNavigation/SteppingNavigation.svelte';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { useAdjacentImages } from '$lib/hooks/useAdjacentImages/useAdjacentImages';
    import {
        datasetNavOptions,
        toWorkflowSampleURL
    } from '$lib/components/Workflow/datasetNavigation';
    import type { NavigationHrefs } from '$lib/extensions';

    interface Props {
        /** Targets of previous and next. Without them, the order of the image grid applies. */
        hrefs?: NavigationHrefs;
    }

    const { hrefs }: Props = $props();

    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type!);
    const collectionId = $derived(page.params.collection_id!);

    const { query: sampleAdjacentQuery } = $derived(
        useAdjacentImages({
            sampleId: page.params.sampleId!,
            collectionId
        })
    );

    const nextURL = $derived.by(() => {
        if (sampleAdjacentQuery.data?.next_sample_id) {
            // A neighbour in a batch opens in workflow mode and keeps stepping in grid order.
            return toWorkflowSampleURL(
                routeHelpers.toSample({
                    sampleId: sampleAdjacentQuery.data.next_sample_id,
                    datasetId,
                    collectionType,
                    collectionId: collectionId
                }),
                sampleAdjacentQuery.data.next_workflow
            );
        }
        return null;
    });

    const prevURL = $derived.by(() => {
        if (sampleAdjacentQuery.data?.previous_sample_id) {
            // A neighbour in a batch opens in workflow mode and keeps stepping in grid order.
            return toWorkflowSampleURL(
                routeHelpers.toSample({
                    sampleId: sampleAdjacentQuery.data.previous_sample_id,
                    datasetId,
                    collectionType,
                    collectionId: collectionId
                }),
                sampleAdjacentQuery.data.previous_workflow
            );
        }
        return null;
    });

    const gridOrderHrefs = $derived(
        sampleAdjacentQuery.data ? { previousHref: prevURL, nextHref: nextURL } : undefined
    );
    const targets = $derived(hrefs ?? gridOrderHrefs);

    // Grid order keeps the sample page on the dataset order, also in workflow mode.
    const gotoTarget = (href: string) => (hrefs ? goto(href) : goto(href, datasetNavOptions));

    const gotoNextSample = () => {
        if (targets?.nextHref) {
            gotoTarget(targets.nextHref);
        }
    };

    const gotoPreviousSample = () => {
        if (targets?.previousHref) {
            gotoTarget(targets.previousHref);
        }
    };

    const { context } = useAnnotationLabelContext();

    $effect(() => {
        if (targets?.nextHref) {
            preloadData(targets.nextHref);
        }
        if (targets?.previousHref) {
            preloadData(targets.previousHref);
        }
    });
</script>

{#if targets}
    <SteppingNavigation
        hasNext={Boolean(targets.nextHref)}
        hasPrevious={Boolean(targets.previousHref)}
        onPrevious={gotoPreviousSample}
        onNext={gotoNextSample}
        isDrawing={context?.isDrawing}
    />
{/if}
