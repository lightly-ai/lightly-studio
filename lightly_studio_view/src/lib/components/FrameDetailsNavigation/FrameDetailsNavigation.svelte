<script lang="ts">
    import { goto } from '$app/navigation';
    import { page } from '$app/state';
    import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import { useAdjacentFrames } from '#lib/hooks/useAdjacentFrames/useAdjacentFrames.ts';
    import { routeHelpers } from '#lib/routes.ts';
    import SteppingNavigation from '../SteppingNavigation/SteppingNavigation.svelte';

    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type!);
    const collectionId = $derived(page.params.collection_id!);
    const sampleId = $derived(page.params.sample_id!);
    const isFromVideos = $derived(Boolean(page.url.searchParams.get('from_video')));

    const { query: sampleAdjacentQuery } = $derived(
        useAdjacentFrames({
            sampleId,
            collectionId,
            fromVideos: isFromVideos
        })
    );

    const sampleAdjacentData = $derived(sampleAdjacentQuery.data);

    function goToNextFrame() {
        const sampleNext = sampleAdjacentData?.next_sample_id;
        if (!sampleNext) return;

        goto(
            routeHelpers.toFramesDetails(
                datasetId,
                collectionType,
                collectionId,
                sampleNext,
                isFromVideos
            )
        );
    }

    function goToPreviousFrame() {
        const samplePrevious = sampleAdjacentData?.previous_sample_id;
        if (!samplePrevious) return;

        goto(
            routeHelpers.toFramesDetails(
                datasetId,
                collectionType,
                collectionId,
                samplePrevious,
                isFromVideos
            )
        );
    }

    const { context } = useAnnotationLabelContext();
</script>

{#if sampleAdjacentData}
    <SteppingNavigation
        hasPrevious={!!sampleAdjacentData.previous_sample_id}
        hasNext={!!sampleAdjacentData.next_sample_id}
        onPrevious={goToPreviousFrame}
        onNext={goToNextFrame}
        isDrawing={context.isDrawing}
    />
{/if}
