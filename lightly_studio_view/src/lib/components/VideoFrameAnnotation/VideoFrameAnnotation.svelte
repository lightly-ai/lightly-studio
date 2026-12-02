<script lang="ts">
    import { SampleAnnotation, SelectableSvgGroup } from '$lib/components';
    import { useSettings } from '$lib/hooks/useSettings';
    import type { BoundingBox } from '$lib/types';
    import { useAnnotation } from '$lib/hooks/useAnnotation/useAnnotation';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { addAnnotationUpdateToUndoStack } from '$lib/services/addAnnotationUpdateToUndoStack';
    import { shouldShowBoundingBoxForAnnotation } from '$lib/utils/shouldShowBoundingBoxForAnnotation';
    import { type VideoFrameView } from '$lib/api/lightly_studio_local';
    import { getBoundingBox } from '../SampleAnnotation/utils';

    const {
        isSelected,
        annotationId,
        sample,
        collectionId,
        isResizable = false,
        toggleAnnotationSelection
    }: {
        collectionId: string;
        isSelected: boolean;
        annotationId: string;
        isResizable?: boolean;
        sample: VideoFrameView;
        toggleAnnotationSelection: (annotationId: string) => void;
    } = $props();
    const { addReversibleAction } = useGlobalStorage();
    const { showAnnotationTextLabelsStore, showBoundingBoxesForSegmentationStore } = useSettings();

    const {
        annotation: annotationResp,
        updateAnnotation,
        updateAnnotationOrThrow
    } = useAnnotation(() => ({
        collectionId,
        annotationId
    }));

    let annotation = $derived(annotationResp.data);

    let selectionBox = $derived(annotation ? getBoundingBox(annotation!) : undefined);
    const showBoundingBox = $derived(
        shouldShowBoundingBoxForAnnotation(annotation, $showBoundingBoxesForSegmentationStore)
    );

    const onBoundingBoxChanged = (bbox: BoundingBox) => {
        const _update = async () => {
            try {
                await updateAnnotation({
                    annotation_id: annotationId,
                    collection_id: collectionId,
                    bounding_box: bbox
                });
                if (annotation)
                    addAnnotationUpdateToUndoStack({
                        annotation,
                        collection_id: collectionId,
                        addReversibleAction,
                        updateAnnotation: updateAnnotationOrThrow,
                        next: { boundingBox: bbox }
                    });
            } catch (error) {
                console.error('Failed to update annotation:', (error as Error).message);
            }
        };
        _update();
    };
</script>

{#if annotation && selectionBox}
    {#key selectionBox}
        <SelectableSvgGroup
            groupId={annotation.sample_id}
            onSelect={toggleAnnotationSelection}
            box={selectionBox}
            {isSelected}
        >
            <SampleAnnotation
                {annotation}
                showLabel={$showAnnotationTextLabelsStore}
                {showBoundingBox}
                imageWidth={sample.video.width}
                constraintBox={{
                    x: 0,
                    y: 0,
                    width: sample.video.width,
                    height: sample.video.height
                }}
                {isResizable}
                {onBoundingBoxChanged}
                isSelectable
            />
        </SelectableSvgGroup>
    {/key}
{/if}
