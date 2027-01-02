<script lang="ts">
    import { PUBLIC_SAMPLES_URL } from '$app/env/public';
    import type {
        AnnotationDetailsWithPayloadView,
        AnnotationUpdateInput,
        ImageAnnotationDetailsView
    } from '#lib/api/lightly_studio_local/index.ts';
    import SampleMetadata from '#lib/components/SampleMetadata/SampleMetadata.svelte';
    import { routeHelpers } from '#lib/routes.ts';
    import type { Collection } from '#lib/services/types.ts';
    import AnnotationDetails from '../AnnotationDetails.svelte';
    import AnnotationViewSampleContainer from '../AnnotationViewSampleContainer/AnnotationViewSampleContainer.svelte';
    import { page } from '$app/state';

    const {
        collection,
        annotationDetails,
        updateAnnotation,
        refetch
    }: {
        collection: Collection;
        annotationDetails: AnnotationDetailsWithPayloadView;
        updateAnnotation: (input: AnnotationUpdateInput) => Promise<void>;
        refetch: () => void;
    } = $props();

    const image = $derived(annotationDetails.parent_sample_data as ImageAnnotationDetailsView);

    const datasetId = $derived(page.params.dataset_id!);
    // On image annotation page, parent sample is always an image
    const sampleCollectionType = 'image';
</script>

<AnnotationDetails
    {annotationDetails}
    {updateAnnotation}
    {refetch}
    collectionId={collection.collection_id!}
    collectionDatasetId={collection.dataset_id}
    parentSample={{
        width: image.width,
        height: image.height,
        url: `${PUBLIC_SAMPLES_URL}/sample/${image.sample.sample_id}`
    }}
>
    {#snippet parentSampleDetails()}
        <AnnotationViewSampleContainer
            href={datasetId && image.sample.collection_id
                ? routeHelpers.toSample({
                      datasetId,
                      collectionType: sampleCollectionType,
                      sampleId: image.sample.sample_id,
                      collectionId: image.sample.collection_id
                  })
                : '#'}
        >
            <SampleMetadata sample={image} showCustomMetadata={false} />
        </AnnotationViewSampleContainer>
    {/snippet}
</AnnotationDetails>
