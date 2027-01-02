import type {
    AnnotationCollectionView,
    AnnotationCreateInput,
    AnnotationLabelTable,
    AnnotationView,
    CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import { buildAnnotationRestoreInput } from '#lib/services/buildAnnotationRestoreInput.ts';

export const ANNOTATION_DELETE_GROUP_ID = 'annotation-delete';

export const addAnnotationDeleteToUndoStack = ({
    annotation,
    labels,
    sources,
    addReversibleAction,
    createAnnotation,
    deleteAnnotation,
    refetch
}: {
    annotation: AnnotationView;
    labels: AnnotationLabelTable[];
    // Sources for the annotation's collection, so undo can recreate it in its original
    // source instead of falling back to the default one. See buildAnnotationRestoreInput.
    sources: AnnotationCollectionView[];
    addReversibleAction: (action: ReversibleAction) => void;
    createAnnotation: (
        input: AnnotationCreateInput,
        options: EditRequestOptions
    ) => Promise<CreateAnnotationResponse>;
    deleteAnnotation: (
        annotationId: string,
        annotationType: string,
        options: EditRequestOptions
    ) => Promise<void>;
    /** The undo and redo wait for a returned promise, so they are complete when the view is current. */
    refetch: () => unknown;
}) => {
    const labelName = annotation.annotation_label.annotation_label_name;
    const label = labels.find((l) => l.annotation_label_name === labelName);
    if (!label?.annotation_label_id) return;

    const annotationInput = buildAnnotationRestoreInput(
        annotation,
        label.annotation_label_id,
        sources
    );

    const execute = async () => {
        const restored = await createAnnotation(annotationInput, HISTORY_REQUEST);
        // Later entries for this annotation must use the new ID.
        annotationIds.replace(annotationIds.resolve(annotation.sample_id), restored.sample_id);
        // The annotation exists again, so a failed refresh must not keep the undo in the history.
        await Promise.allSettled([refetch()]);
    };

    const redo = async () => {
        await deleteAnnotation(
            annotationIds.resolve(annotation.sample_id),
            annotation.annotation_type,
            HISTORY_REQUEST
        );
        // The annotation is gone, so a failed refresh must not keep the redo in the history.
        await Promise.allSettled([refetch()]);
    };

    addReversibleAction({
        id: `annotation-delete-${annotation.sample_id}-${Date.now()}`,
        description: 'Delete annotation',
        execute,
        redo,
        timestamp: new Date(),
        groupId: ANNOTATION_DELETE_GROUP_ID
    });
};
