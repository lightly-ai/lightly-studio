import type {
    AnnotationCreateInput,
    CreateAnnotationResponse
} from '$lib/api/lightly_studio_local';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '$lib/hooks/useReversibleActions';
import { ANNOTATION_CREATE_GROUP_ID } from '$lib/services/addAnnotationCreateToUndoStack';
import { annotationIds } from '$lib/services/annotationIdMap';

interface CreatedAnnotation {
    annotation: Pick<CreateAnnotationResponse, 'sample_id' | 'annotation_type'>;
    /** The exact input of the create, so a redo can send it again. */
    input: AnnotationCreateInput;
}

interface AddAnnotationsCreateToUndoStackParams {
    created: CreatedAnnotation[];
    addReversibleAction: (action: ReversibleAction) => void;
    deleteAnnotation: (
        annotationId: string,
        annotationType: string,
        options: EditRequestOptions
    ) => Promise<void>;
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
        for (const entry of entries) {
            if (entry.isDeleted) continue;
            await deleteAnnotation(
                annotationIds.resolve(entry.annotation.sample_id),
                entry.annotation.annotation_type,
                HISTORY_REQUEST
            );
            entry.isDeleted = true;
        }
        refetch();
    };

    const redo = async () => {
        for (const entry of entries) {
            if (!entry.isDeleted) continue;
            const restored = await createAnnotation(entry.input, HISTORY_REQUEST);
            // Later entries for this annotation must use the new ID.
            annotationIds.replace(
                annotationIds.resolve(entry.annotation.sample_id),
                restored.sample_id
            );
            entry.isDeleted = false;
        }
        refetch();
    };

    addReversibleAction({
        id: `annotations-create-${created[0]?.annotation.sample_id}-${Date.now()}`,
        description,
        execute,
        redo,
        timestamp: new Date(),
        groupId: ANNOTATION_CREATE_GROUP_ID
    });
};
