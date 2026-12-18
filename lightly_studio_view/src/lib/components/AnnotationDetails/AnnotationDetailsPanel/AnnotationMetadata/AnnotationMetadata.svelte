<script lang="ts">
    import Segment from '#lib/components/Segment/Segment.svelte';
    import { isClassificationAnnotation } from '#lib/services/types.ts';
    import { formatConfidence, formatInteger } from '#lib/utils/index.ts';
    import { getBoundingBox } from '#lib/components/SampleAnnotation/utils.ts';
    import { ANNOTATION_TYPES } from '#lib/constants.ts';
    import { page } from '$app/state';
    import AnnotationMetadataItem from './AnnotationMetadataItem/AnnotationMetadataItem.svelte';
    import AnnotationMetadataLabel from './AnnotationMetadataLabel/AnnotationMetadataLabel.svelte';
    import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';

    const {
        annotation,
        onUpdate
    }: {
        annotation: AnnotationView;
        onUpdate?: () => void;
    } = $props();

    const collectionId = $derived(page.params.collection_id!);

    const annotationMetadata = $derived.by(() => {
        if (!annotation) {
            return [];
        }
        let annotationsMetadata = [
            {
                id: 'label',
                label: 'Label:',
                value: annotation?.annotation_label?.annotation_label_name
            },
            {
                id: 'type',
                label: 'Type:',
                value:
                    ANNOTATION_TYPES[annotation.annotation_type as keyof typeof ANNOTATION_TYPES] ||
                    'Unknown'
            }
        ];

        if (annotation && !isClassificationAnnotation(annotation)) {
            const { height, width } = getBoundingBox(annotation);
            annotationsMetadata = [
                {
                    id: 'height',
                    label: 'Height:',
                    value: formatInteger(Math.round(height)) + 'px'
                },
                {
                    id: 'width',
                    label: 'Width:',
                    value: formatInteger(Math.round(width)) + 'px'
                },
                ...annotationsMetadata
            ];
        }

        const formattedConfidence = formatConfidence(annotation.confidence);
        if (formattedConfidence != null) {
            annotationsMetadata = [
                ...annotationsMetadata,
                {
                    id: 'confidence',
                    label: 'Confidence:',
                    value: formattedConfidence
                }
            ];
        }

        if (annotation.object_track_number != null) {
            annotationsMetadata = [
                ...annotationsMetadata,
                {
                    id: 'object_track_number',
                    label: 'Track ID:',
                    value: `${annotation.object_track_number}`
                }
            ];
        }
        return annotationsMetadata;
    });
    const { isEditingMode } = page.data.globalStorage;
</script>

{#if annotationMetadata.length > 0}
    <Segment title="Annotation details">
        <div class="flex flex-col gap-4">
            <div class="grid grid-cols-[6rem_minmax(0,1fr)] gap-y-3 text-diffuse-foreground">
                {#each annotationMetadata as { label, value, id } (label)}
                    {#if id === 'label' && isEditingMode}
                        <AnnotationMetadataLabel
                            {onUpdate}
                            annotationId={annotation.sample_id}
                            {collectionId}
                            {label}
                            {value}
                            {isEditingMode}
                        />
                    {:else}
                        <AnnotationMetadataItem {label} {id} {value} />
                    {/if}
                {/each}
            </div>
        </div>
    </Segment>
{/if}
