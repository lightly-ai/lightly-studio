<script lang="ts">
    import { Card, CardContent } from '$lib/components';
    import {
        type AnnotationView,
        type CaptionView,
        type TagTable
    } from '$lib/api/lightly_studio_local';
    import SegmentTags from '$lib/components/SegmentTags/SegmentTags.svelte';
    import SampleDetailsAnnotationSegment from '../SampleDetailsAnnotationSegment/SampleDetailsAnnotationSegment.svelte';
    import SampleDetailsCaptionSegment from '../SampleDetailsCaptionsSegment/SampleDetailsCaptionSegment.svelte';
    import SampleDetailsClassificationSegment from '../SampleDetailsClassificationSegment/SampleDetailsClassificationSegment.svelte';
    import { type Snippet } from 'svelte';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { useWorkflowFileContext } from '$lib/contexts/WorkflowFile.svelte';
    import WorkflowInstructions from '$lib/components/Workflow/WorkflowInstructions/WorkflowInstructions.svelte';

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
        /** Content at the top of the panel, above the tags. */
        header?: Snippet;
    };
    let {
        annotationsIdsToHide = $bindable<Set<string>>(new Set()),
        sample,
        onUpdate,
        collectionId,
        isPanModeEnabled,
        metadataItem,
        header
    }: Props = $props();

    const { context: annotationLabelContext } = useAnnotationLabelContext();
    const workflow = useWorkflowFileContext();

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

<Card className="h-full">
    <CardContent className="h-full flex flex-col">
        <div
            class="flex h-full min-h-0 flex-col space-y-4 overflow-y-auto px-1 dark:[color-scheme:dark]"
        >
            {#if workflow?.file}
                <WorkflowInstructions file={workflow.file} />
            {/if}
            {@render header?.()}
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
    </CardContent>
</Card>
