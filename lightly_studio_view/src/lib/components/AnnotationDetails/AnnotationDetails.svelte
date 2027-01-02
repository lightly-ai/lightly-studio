<script lang="ts">
    import { routeHelpers } from '#lib/routes.ts';
    import AnnotationDetailsPanel from './AnnotationDetailsPanel/AnnotationDetailsPanel.svelte';
    import AnnotationDetailsBreadcrumb from './AnnotationDetailsBreadcrumb/AnnotationDetailsBreadcrumb.svelte';
    import {
        type AnnotationDetailsWithPayloadView,
        type AnnotationUpdateInput,
        type AnnotationView
    } from '#lib/api/lightly_studio_local/index.ts';
    import { type Snippet } from 'svelte';
    import SampleDetailsPanel from '../SampleDetails/SampleDetailsPanel.svelte';
    import { goto } from '$app/navigation';
    import AnnotationDetailsNavigation from './AnnotationDetailsNavigation/AnnotationDetailsNavigation.svelte';
    import AnnotationDetailsSelectableBox from './AnnotationDetailsSelectableBox/AnnotationDetailsSelectableBox.svelte';
    import { page } from '$app/state';
    import { getAnnotationWithPayloadOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
    import { useQueryClient } from '@tanstack/svelte-query';
    import { createQueryAnnotationsCache } from '#lib/services/maskEditStore/index.ts';

    type SampleProperties = {
        width: number;
        height: number;
        url: string;
    };

    const {
        annotationDetails,
        parentSample,
        parentSampleDetails,
        refetch,
        collectionId,
        collectionDatasetId
    }: {
        annotationDetails: AnnotationDetailsWithPayloadView;
        parentSample: SampleProperties;
        parentSampleDetails: Snippet;
        updateAnnotation: (input: AnnotationUpdateInput) => Promise<void>;
        refetch: () => void;
        collectionId: string;
        collectionDatasetId: string;
    } = $props();

    // Get datasetId from URL params for navigation
    const datasetId = $derived(page.params.dataset_id!);

    const handleEscape = () => {
        if (datasetId) {
            // Navigate back to annotations list using datasetId from URL
            // The collectionType should be 'annotation' and collectionId is the current annotation collection
            goto(
                routeHelpers.toAnnotations(
                    datasetId,
                    'annotation', // Annotation collection type
                    collectionId // Current annotation collection ID
                )
            );
        } else {
            goto('/');
        }
    };

    // Viewing an annotation does not change the class for new annotations: only a pick does.
    let annotation: AnnotationView = $derived(annotationDetails.annotation);
    // A primitive, so a reload that gives a new annotation object keeps the cache.
    const annotationId = $derived(annotation.sample_id);

    const queryClient = useQueryClient();
    const annotationsCache = $derived(
        createQueryAnnotationsCache(
            queryClient,
            getAnnotationWithPayloadOptions({ path: { sample_id: annotationId } }),
            (details) => (details ? [details.annotation] : [])
        )
    );
</script>

<SampleDetailsPanel
    {collectionId}
    sampleId={annotation.sample_id}
    sampleURL={parentSample.url}
    isOnAnnotationDetailsView={true}
    sample={{
        sample_id: annotation.parent_sample_id,
        width: parentSample.width,
        height: parentSample.height,
        annotations: [annotation],
        tags: [],
        captions: []
    }}
    {annotationsCache}
    {refetch}
    {handleEscape}
>
    {#snippet children()}
        <AnnotationDetailsNavigation {collectionDatasetId} />
    {/snippet}
    {#snippet breadcrumb({ collection: rootCollection })}
        <AnnotationDetailsBreadcrumb {rootCollection} />
    {/snippet}
    {#snippet selectableBox()}
        <AnnotationDetailsSelectableBox {collectionId} sampleId={annotation.sample_id} />
    {/snippet}
    {#snippet sidePanelItem()}
        <AnnotationDetailsPanel {annotation} onUpdate={refetch} {collectionId}>
            {@render parentSampleDetails()}
        </AnnotationDetailsPanel>
    {/snippet}
</SampleDetailsPanel>
