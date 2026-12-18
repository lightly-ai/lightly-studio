import type { AnnotationUpdateInput } from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';

export const ANNOTATION_LABEL_CHANGE_GROUP_ID = 'annotation-label-change';

interface AnnotationWithLabel {
    sample_id: string;
    annotation_label: {
        annotation_label_name: string;
    };
}

export const addAnnotationLabelChangeToUndoStack = ({
    annotations,
    nextLabelName,
    collectionId,
    addReversibleAction,
    updateAnnotations,
    refresh
}: {
    annotations: AnnotationWithLabel[];
    /** The label that all annotations have after the change. */
    nextLabelName: string;
    collectionId: string;
    addReversibleAction: (action: ReversibleAction) => void;
    updateAnnotations: (
        inputs: AnnotationUpdateInput[],
        options: EditRequestOptions
    ) => Promise<void>;
    refresh: () => void;
}) => {
    const previousLabels = annotations.map((annotation) => ({
        annotationId: annotation.sample_id,
        labelName: annotation.annotation_label.annotation_label_name
    }));

    const execute = async () => {
        await updateAnnotations(
            previousLabels.map(({ annotationId, labelName }) => ({
                annotation_id: annotationIds.resolve(annotationId),
                label_name: labelName,
                collection_id: collectionId
            })),
            HISTORY_REQUEST
        );
        refresh();
    };

    const redo = async () => {
        await updateAnnotations(
            previousLabels.map(({ annotationId }) => ({
                annotation_id: annotationIds.resolve(annotationId),
                label_name: nextLabelName,
                collection_id: collectionId
            })),
            HISTORY_REQUEST
        );
        refresh();
    };

    const count = annotations.length;
    addReversibleAction({
        id: `annotation-label-change-${Date.now()}`,
        description:
            count > 1
                ? `Change annotation class of ${count} annotations`
                : 'Change annotation class',
        execute,
        redo,
        timestamp: new Date(),
        groupId: ANNOTATION_LABEL_CHANGE_GROUP_ID
    });
};
