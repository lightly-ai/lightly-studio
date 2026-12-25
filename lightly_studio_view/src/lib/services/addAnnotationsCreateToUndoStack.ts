import type {
    AnnotationCreateInput,
    CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';
import { ANNOTATION_CREATE_GROUP_ID } from './addAnnotationCreateToUndoStack';
import { annotationIds } from './annotationIdMap';

interface CreatedAnnotation {
    annotationId: string;
    annotationType: string;
    /** The exact input of the create, so a redo can send it again. */
    input: AnnotationCreateInput;
}

interface AddAnnotationsCreateToUndoStackParams {
    created: CreatedAnnotation[];
    /** The undo stack when the action started. The edits added since stay above the entry. */
    undoStackBefore: ReversibleAction[];
    addReversibleAction: (action: ReversibleAction, undoStackBefore: ReversibleAction[]) => void;
    /** Must not refresh: the entry refreshes once for all the annotations. */
    deleteAnnotation: (
        annotationId: string,
        annotationType: string,
        options: EditRequestOptions
    ) => Promise<void>;
    /** Must not refresh: the entry refreshes once for all the annotations. */
    createAnnotation: (
        input: AnnotationCreateInput,
        options: EditRequestOptions
    ) => Promise<CreateAnnotationResponse>;
    refetch: () => void;
    /** The name of the action that the undo reverts. */
    description: string;
}

/** Adds one entry that undoes, and redoes, all the annotations that one action created. */
export const addAnnotationsCreateToUndoStack = ({
    created,
    undoStackBefore,
    addReversibleAction,
    deleteAnnotation,
    createAnnotation,
    refetch,
    description
}: AddAnnotationsCreateToUndoStackParams) => {
    // A failed request keeps the entry in the history. The flags let a retry skip the
    // annotations that the failed step already changed.
    const entries = created.map((item) => ({ ...item, isDeleted: false }));

    const execute = async () => {
        // Before the first request, because a clear during the undo resets the ID map.
        const currentIds = entries.map((entry) => annotationIds.resolve(entry.annotationId));
        try {
            for (const [index, entry] of entries.entries()) {
                if (entry.isDeleted) continue;
                await deleteAnnotation(currentIds[index], entry.annotationType, HISTORY_REQUEST);
                entry.isDeleted = true;
            }
        } finally {
            refetch();
        }
    };

    const redo = async () => {
        try {
            for (const entry of entries) {
                if (!entry.isDeleted) continue;
                const restored = await createAnnotation(entry.input, HISTORY_REQUEST);
                // Later entries for this annotation must use the new ID.
                annotationIds.replace(
                    annotationIds.resolve(entry.annotationId),
                    restored.sample_id
                );
                entry.isDeleted = false;
            }
        } finally {
            refetch();
        }
    };

    addReversibleAction(
        {
            id: `annotations-create-${created[0]?.annotationId}-${Date.now()}`,
            description,
            execute,
            redo,
            timestamp: new Date(),
            groupId: ANNOTATION_CREATE_GROUP_ID
        },
        undoStackBefore
    );
};
