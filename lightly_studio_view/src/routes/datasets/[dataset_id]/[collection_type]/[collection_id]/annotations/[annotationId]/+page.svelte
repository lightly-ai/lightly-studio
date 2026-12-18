<script lang="ts">
    import { SampleType } from '#lib/api/lightly_studio_local/types.gen.js';
    import { SampleDetailsPageContainer } from '#lib/components/index.ts';
    import ImageAnnotationDetails from '#lib/components/AnnotationDetails/ImageAnnotationDetails/ImageAnnotationDetails.svelte';
    import VideoFrameAnnotationDetails from '#lib/components/AnnotationDetails/VideoFrameAnnotationDetails/VideoFrameAnnotationDetails.svelte';
    import type { PageData } from './$types.js';
    import { useAnnotationDetails } from '#lib/hooks/useAnnotationDetails/useAnnotationsDetails.js';

    import { page } from '$app/state';

    const { data }: { data: PageData } = $props();
    const { collection } = $derived(data);

    const collectionId = $derived(page.params.collection_id!);

    const annotationId = $derived(page.params.annotationId!);

    const {
        annotation: annotationDetailsResponse,
        updateAnnotation,
        refetch
    } = $derived(
        useAnnotationDetails({
            collectionId,
            annotationId
        })
    );
</script>

<SampleDetailsPageContainer data-testid="annotation-details">
    {#if annotationDetailsResponse.data && annotationId && collection}
        {#if annotationDetailsResponse.data.parent_sample_type == SampleType.VIDEO_FRAME}
            <VideoFrameAnnotationDetails
                annotationDetails={annotationDetailsResponse.data}
                {updateAnnotation}
                {refetch}
                {collection}
            />
        {:else if annotationDetailsResponse.data.parent_sample_type == SampleType.IMAGE}
            <ImageAnnotationDetails
                annotationDetails={annotationDetailsResponse.data}
                {updateAnnotation}
                {refetch}
                {collection}
            />
        {/if}
    {/if}
</SampleDetailsPageContainer>
