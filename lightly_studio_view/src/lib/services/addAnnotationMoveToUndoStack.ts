import type {
    AnnotationCreateInput,
    CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';

export const ANNOTATION_MOVE_GROUP_ID = 'annotation-move';

/**
 * Adds the undo and redo of a move by copy. It re-creates the original in its source first,
 * then deletes the copy, so a failed step leaves both annotations instead of none. The
 * re-created original gets a new ID, and like the undo of a delete it has no confidence. The
 * redo creates the copy again and deletes the original in the same order.
 */
export const addAnnotationMoveToUndoStack = ({
    copy,
    original,
    copyInput,
    originalId,
    addReversibleAction,
    createAnnotation,
    deleteAnnotation,
    refetch
}: {
    copy: { sample_id: string; annotation_type: string };
    /** The original as it was, or null when the move could not delete it. */
    original: AnnotationCreateInput | null;
    /** The copy as it was created, in the target source. */
    copyInput: AnnotationCreateInput;
    /** The ID of the original, which the undo of an earlier move of it still holds. */
    originalId: string;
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
    refetch: () => void;
}) => {
    // A failed delete leaves the action on the stack, and a retry of the same step must not create
    // a second annotation. Each flag is cleared when its step completes.
    let isUndoCreated = false;
    let isRedoCreated = false;

    const execute = async () => {
        if (original && !isUndoCreated) {
            const recreated = await createAnnotation(original, HISTORY_REQUEST);
            isUndoCreated = true;
            annotationIds.replace(annotationIds.resolve(originalId), recreated.sample_id);
        }
        await deleteAnnotation(
            annotationIds.resolve(copy.sample_id),
            copy.annotation_type,
            HISTORY_REQUEST
        );
        isUndoCreated = false;
        refetch();
    };

    const redo = async () => {
        if (!isRedoCreated) {
            const recreated = await createAnnotation(copyInput, HISTORY_REQUEST);
            isRedoCreated = true;
            annotationIds.replace(annotationIds.resolve(copy.sample_id), recreated.sample_id);
        }
        if (original) {
            await deleteAnnotation(
                annotationIds.resolve(originalId),
                original.annotation_type,
                HISTORY_REQUEST
            );
        }
        isRedoCreated = false;
        refetch();
    };

    addReversibleAction({
        id: `annotation-move-${copy.sample_id}-${Date.now()}`,
        description: 'Move annotation',
        execute,
        redo,
        timestamp: new Date(),
        groupId: ANNOTATION_MOVE_GROUP_ID
    });
};
