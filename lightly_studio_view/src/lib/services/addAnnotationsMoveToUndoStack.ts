import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '$lib/hooks/useReversibleActions';
import { annotationIds } from '$lib/services/annotationIdMap';

export const ANNOTATIONS_MOVE_GROUP_ID = 'annotations-move';

/**
 * Adds the undo and redo of a move of annotations to a different source. The undo moves the
 * copies back to the original source, and then removes the tag if the move added it. The
 * moved-back annotations get new IDs, and like the undo of a delete they have no confidence.
 * The redo moves them again and adds the tag again.
 */
export const addAnnotationsMoveToUndoStack = ({
    originalIds,
    copyIds,
    originalSourceId,
    targetSourceId,
    addedTag,
    addReversibleAction,
    moveAnnotationsToSource,
    refetch
}: {
    /** The IDs before the move. */
    originalIds: string[];
    /** The IDs after the move, in the order of `originalIds`. */
    copyIds: string[];
    originalSourceId: string;
    targetSourceId: string;
    /** The tag that the move added to the sample, or null when it added none. */
    addedTag: { add: () => Promise<void>; remove: () => Promise<void> } | null;
    addReversibleAction: (action: ReversibleAction) => void;
    moveAnnotationsToSource: (
        annotationIds: string[],
        targetSourceId: string,
        options: EditRequestOptions
    ) => Promise<string[]>;
    refetch: () => void;
}) => {
    // The new annotations continue the history of `idsToRemap`, so older entries that hold
    // these IDs act on the new annotations.
    const moveAndRemapIds = async (
        idsToMove: string[],
        idsToRemap: string[],
        sourceId: string
    ): Promise<void> => {
        const movedIds = await moveAnnotationsToSource(
            idsToMove.map((id) => annotationIds.resolve(id)),
            sourceId,
            HISTORY_REQUEST
        );
        idsToRemap.forEach((id, index) =>
            annotationIds.replace(annotationIds.resolve(id), movedIds[index])
        );
    };

    const execute = async () => {
        await moveAndRemapIds(copyIds, originalIds, originalSourceId);
        await addedTag?.remove();
        refetch();
    };

    const redo = async () => {
        await moveAndRemapIds(originalIds, copyIds, targetSourceId);
        await addedTag?.add();
        refetch();
    };

    addReversibleAction({
        id: `annotations-move-${copyIds[0]}-${Date.now()}`,
        description: `Move ${copyIds.length} annotations`,
        execute,
        redo,
        timestamp: new Date(),
        groupId: ANNOTATIONS_MOVE_GROUP_ID
    });
};
