import type {
    AnnotationCreateInput,
    AnnotationView,
    CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction,
    type ReversibleActionCallback
} from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';

export const ANNOTATION_CREATE_GROUP_ID = 'annotation-create';
export const ANNOTATION_DUPLICATE_GROUP_ID = 'annotation-duplicate';

export const addAnnotationCreateToUndoStack = ({
    annotation,
    addReversibleAction,
    deleteAnnotation,
    refetch,
    onUndo,
    onDelete,
    redoWith,
    description = 'Create annotation',
    groupId = ANNOTATION_CREATE_GROUP_ID
}: {
    annotation: AnnotationView;
    addReversibleAction: (action: ReversibleAction) => void;
    deleteAnnotation: (
        annotationId: string,
        annotationType: string,
        options: EditRequestOptions
    ) => Promise<void>;
    refetch: () => void;
    onUndo?: ReversibleActionCallback;
    /** Called after deletion succeeds, before refetch. Use to clean up UI state
     *  (e.g. clear the selected annotation ID from context). */
    onDelete?: ReversibleActionCallback;
    /** Makes the entry redoable: redo sends `input` again, the exact input the create sent.
     *  Without it, the entry is undo-only. */
    redoWith?: {
        createAnnotation: (
            input: AnnotationCreateInput,
            options: EditRequestOptions
        ) => Promise<CreateAnnotationResponse>;
        input: AnnotationCreateInput;
    };
    /** The name of the action that the undo reverts. */
    description?: string;
    /** The undo group of the entry. */
    groupId?: string;
}) => {
    const execute = async () => {
        await deleteAnnotation(
            annotationIds.resolve(annotation.sample_id),
            annotation.annotation_type,
            HISTORY_REQUEST
        );
        await onUndo?.();
        await onDelete?.();
        refetch();
    };

    const redo = buildRedo({ annotation, redoWith, refetch });

    addReversibleAction({
        id: `annotation-create-${annotation.sample_id}-${Date.now()}`,
        description,
        execute,
        ...(redo && { redo }),
        timestamp: new Date(),
        groupId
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
    return async () => {
        const created = await redoWith.createAnnotation(redoWith.input, HISTORY_REQUEST);
        // Later entries for this annotation must use the new ID.
        annotationIds.replace(annotationIds.resolve(annotation.sample_id), created.sample_id);
        refetch();
    };
};
