<script lang="ts">
    import {
        type AnnotationView,
        type CaptionView,
        type TagTable
    } from '$lib/api/lightly_studio_local';
    import SegmentTags from '$lib/components/SegmentTags/SegmentTags.svelte';
    import SampleDetailsAnnotationSegment from '$lib/components/SampleDetails/SampleDetailsAnnotationSegment/SampleDetailsAnnotationSegment.svelte';
    import SampleDetailsCaptionSegment from '$lib/components/SampleDetails/SampleDetailsCaptionsSegment/SampleDetailsCaptionSegment.svelte';
    import SampleDetailsClassificationSegment from '$lib/components/SampleDetails/SampleDetailsClassificationSegment/SampleDetailsClassificationSegment.svelte';
    import { type Snippet } from 'svelte';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';

    type Props = {
        sample: {
            annotations?: AnnotationView[];
            captions?: CaptionView[];
            sample_id: string;
            tags?: TagTable[];
        };
        onUpdate: () => void;
        annotationsIdsToHide: Set<string>;
        collectionId: string;
        isPanModeEnabled: boolean;
        metadataItem?: Snippet;
    };
    let {
        annotationsIdsToHide = $bindable<Set<string>>(new Set()),
        sample,
        onUpdate,
        collectionId,
        isPanModeEnabled,
        metadataItem
    }: Props = $props();

    const { context: annotationLabelContext } = useAnnotationLabelContext();

    // Auto-scroll to selected annotation
    $effect(() => {
        // Auto-scroll if annotations have changed
        void sample.annotations;
        const annotationId =
            annotationLabelContext.annotationId ?? annotationLabelContext.lastCreatedAnnotationId;
        if (annotationId) {
            const element = document.querySelector(`button[data-annotation-id="${annotationId}"]`);
            if (element) {
                element.scrollIntoView({
                    behavior: 'smooth',
                    block: 'nearest',
                    inline: 'nearest'
                });
            }
        }
    });
</script>

<div class="flex flex-col space-y-4">
    {#key sample.sample_id}
        <SegmentTags
            tags={sample.tags ?? []}
            {collectionId}
            sampleId={sample.sample_id}
            onRefetch={onUpdate}
        />
    {/key}
    <SampleDetailsAnnotationSegment
        bind:annotationsIdsToHide
        {collectionId}
        {isPanModeEnabled}
        refetch={onUpdate}
        annotations={sample.annotations ?? []}
        sampleId={sample.sample_id}
    />
    <SampleDetailsClassificationSegment
        {collectionId}
        refetch={onUpdate}
        annotations={sample.annotations ?? []}
        sampleId={sample.sample_id}
    />

    <SampleDetailsCaptionSegment
        refetch={onUpdate}
        captions={sample?.captions ?? []}
        sampleId={sample.sample_id}
    />
    {#if metadataItem}
        {@render metadataItem()}
    {/if}
</div>
