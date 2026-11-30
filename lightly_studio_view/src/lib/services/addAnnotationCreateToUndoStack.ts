import type {
    AnnotationCollectionView,
    AnnotationCreateInput,
    AnnotationLabelTable,
    AnnotationView,
    CreateAnnotationResponse
} from '$lib/api/lightly_studio_local';
import type { ReversibleAction, ReversibleActionCallback } from '$lib/hooks/useReversibleActions';
import { annotationIds } from '$lib/services/annotationIdMap';
import { buildAnnotationRestoreInput } from '$lib/services/buildAnnotationRestoreInput';

export const ANNOTATION_CREATE_GROUP_ID = 'annotation-create';

export const addAnnotationCreateToUndoStack = ({
    annotation,
    addReversibleAction,
    deleteAnnotation,
    refetch,
    onUndo,
    onDelete,
    redoWith
}: {
    annotation: AnnotationView;
    addReversibleAction: (action: ReversibleAction) => void;
    deleteAnnotation: (annotationId: string, annotationType: string) => Promise<void>;
    refetch: () => void;
    onUndo?: ReversibleActionCallback;
    /** Called after deletion succeeds, before refetch. Use to clean up UI state
     *  (e.g. clear the selected annotation ID from context). */
    onDelete?: ReversibleActionCallback;
    /** Makes the entry redoable: redo creates the annotation again in its class and source.
     *  Without it, the entry is undo-only. */
    redoWith?: {
        createAnnotation: (input: AnnotationCreateInput) => Promise<CreateAnnotationResponse>;
        labels: AnnotationLabelTable[];
        sources: AnnotationCollectionView[];
    };
}) => {
    const execute = async () => {
        await deleteAnnotation(
            annotationIds.resolve(annotation.sample_id),
            annotation.annotation_type
        );
        await onUndo?.();
        await onDelete?.();
        refetch();
    };

    const redo = buildRedo({ annotation, redoWith, refetch });

    addReversibleAction({
        id: `annotation-create-${annotation.sample_id}-${Date.now()}`,
        description: `create annotation`,
        execute,
        ...(redo && { redo }),
        timestamp: new Date(),
        groupId: ANNOTATION_CREATE_GROUP_ID
    });
};

const buildRedo = ({
    annotation,
    redoWith,
    refetch
}: {
    annotation: AnnotationView;
    redoWith: Parameters<typeof addAnnotationCreateToUndoStack>[0]['redoWith'];
    refetch: () => void;
}): (() => Promise<void>) | undefined => {
    if (!redoWith) return undefined;
    const labelName = annotation.annotation_label.annotation_label_name;
    const label = redoWith.labels.find((l) => l.annotation_label_name === labelName);
    if (!label?.annotation_label_id) return undefined;

    const input = buildAnnotationRestoreInput(
        annotation,
        label.annotation_label_id,
        redoWith.sources
    );
    return async () => {
        const created = await redoWith.createAnnotation(input);
        // Later entries for this annotation must use the new ID.
        annotationIds.replace(annotationIds.resolve(annotation.sample_id), created.sample_id);
        refetch();
    };
};
