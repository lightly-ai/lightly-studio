<script lang="ts">
    import { page } from '$app/state';
    import { goto, preloadData } from '$app/navigation';
    import { routeHelpers } from '#lib/routes.ts';
    import SteppingNavigation from '#lib/components/SteppingNavigation/SteppingNavigation.svelte';
    import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import { useAdjacentImages } from '#lib/hooks/useAdjacentImages/useAdjacentImages.ts';
    import type { NavigationHrefs } from '#lib/extensions/index.ts';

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
            return routeHelpers.toSample({
                sampleId: sampleAdjacentQuery.data?.next_sample_id,
                datasetId,
                collectionType,
                collectionId: collectionId
            });
        }
        return null;
    });

    const prevURL = $derived.by(() => {
        if (sampleAdjacentQuery.data?.previous_sample_id) {
            return routeHelpers.toSample({
                sampleId: sampleAdjacentQuery.data?.previous_sample_id,
                datasetId,
                collectionType,
                collectionId: collectionId
            });
        }
        return null;
    });

    const gridOrderHrefs = $derived(
        sampleAdjacentQuery.data ? { previousHref: prevURL, nextHref: nextURL } : undefined
    );
    const targets = $derived(hrefs ?? gridOrderHrefs);

    const gotoNextSample = () => {
        if (targets?.nextHref) {
            goto(targets.nextHref);
        }
    };

    const gotoPreviousSample = () => {
        if (targets?.previousHref) {
            goto(targets.previousHref);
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
