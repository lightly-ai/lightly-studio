import type { AnnotationUpdateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import {
    computeBoundingBoxFromMask,
    encodeBinaryMaskToRLE
} from '#lib/components/SampleAnnotation/utils.ts';
import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
import type { BoundingBox } from '#lib/types.ts';
import { toast } from 'svelte-sonner';
import { useGlobalStorage } from './useGlobalStorage';
import { addAnnotationUpdateToUndoStack } from '#lib/services/addAnnotationUpdateToUndoStack.ts';
import type { EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';

interface UpdateSegmentationMaskParams {
    workingMask: Uint8Array;
    bbox: BoundingBox;
    selectedAnnotation: AnnotationView;
    update: (input: AnnotationUpdateInput, options?: EditRequestOptions) => Promise<void>;
}

export function useSegmentationMaskEraser({
    collectionId,
    sample,
    refetch
}: {
    collectionId: string;
    sample: {
        width: number;
        height: number;
    };
    refetch?: () => void;
}) {
    const { addReversibleAction } = useGlobalStorage();
    const { context: annotationLabelContext } = useAnnotationLabelContext();

    const finishErase = async (
        workingMask: Uint8Array | null,
        selectedAnnotation: AnnotationView | null,
        update?: (input: AnnotationUpdateInput, options?: EditRequestOptions) => Promise<void>,
        remove?: () => Promise<void>
    ) => {
        annotationLabelContext.isDrawing = false;

        if (!workingMask || !selectedAnnotation) {
            return;
        }

        const bbox: BoundingBox | null = computeBoundingBoxFromMask(
            workingMask,
            sample.width,
            sample.height
        );

        if (!bbox) {
            await deleteAnnotation(remove);
            return;
        }

        if (!update) return;

        await updateSegmentationMask({ workingMask, bbox, selectedAnnotation, update });
    };

    const deleteAnnotation = async (remove?: () => Promise<void>) => {
        try {
            await remove?.();
            refetch?.();
        } catch (error) {
            toast.error('Failed to delete annotation. Please try again.');
            console.error('Error deleting annotation:', error);
        }
    };

    const updateSegmentationMask = async ({
        workingMask,
        bbox,
        selectedAnnotation,
        update
    }: UpdateSegmentationMaskParams) => {
        const rle = encodeBinaryMaskToRLE(workingMask);

        try {
            await update({
                annotation_id: selectedAnnotation.sample_id,
                collection_id: collectionId,
                bounding_box: bbox,
                segmentation_mask: rle
            });

            addAnnotationUpdateToUndoStack({
                annotation: selectedAnnotation,
                collection_id: collectionId,
                addReversibleAction,
                updateAnnotation: update
            });

            refetch?.();
        } catch (err) {
            console.error(err);
            toast.error('Failed to update segmentation');
        }
    };

    return { finishErase };
}
