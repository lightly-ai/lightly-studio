import { type AnnotationUpdateInput, type AnnotationView } from '$lib/api/lightly_studio_local';
import { getBoundingBox } from '$lib/components/SampleAnnotation/utils';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction,
    type ReversibleActionCallback
} from '$lib/hooks/useReversibleActions';
import { annotationIds } from '$lib/services/annotationIdMap';
import type { BoundingBox } from '$lib/types';

export const BBOX_CHANGE_ANNOTATION_DETAILS = `bbox-change-annotation-details`;

export const addAnnotationUpdateToUndoStack = ({
    annotation,
    collection_id,
    addReversibleAction,
    updateAnnotation,
    onUndo,
    next
}: {
    annotation: AnnotationView;
    collection_id: string;
    addReversibleAction: (action: ReversibleAction) => void;
    updateAnnotation: (input: AnnotationUpdateInput, options: EditRequestOptions) => Promise<void>;
    onUndo?: ReversibleActionCallback;
    /** The state after the change. Without it, the action cannot be redone. */
    next?: {
        boundingBox: BoundingBox;
        segmentationMask?: AnnotationUpdateInput['segmentation_mask'];
    };
}) => {
    const prevBoundingBox = getBoundingBox(annotation);

    const execute = async () => {
        const revertAnnotation = {
            annotation_id: annotationIds.resolve(annotation.sample_id),
            collection_id: collection_id,
            bounding_box: prevBoundingBox,
            segmentation_mask: annotation?.segmentation_details?.segmentation_mask
        };

        await updateAnnotation(revertAnnotation, HISTORY_REQUEST);
        await onUndo?.();
    };

    const redo = next
        ? async () => {
              await updateAnnotation(
                  {
                      annotation_id: annotationIds.resolve(annotation.sample_id),
                      collection_id: collection_id,
                      bounding_box: next.boundingBox,
                      segmentation_mask: next.segmentationMask
                  },
                  HISTORY_REQUEST
              );
              await onUndo?.();
          }
        : undefined;

    addReversibleAction({
        id: `bbox-change-${annotation.sample_id}-${Date.now()}`,
        description: 'bounding box change',
        execute,
        redo,
        timestamp: new Date(),
        groupId: BBOX_CHANGE_ANNOTATION_DETAILS
    });
};
