import type {
    CaptionCreateInput,
    CreateCaptionResponse
} from '#lib/api/lightly_studio_local/index.ts';
import {
    HISTORY_REQUEST,
    type EditRequestOptions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';

export const CAPTION_DELETE_GROUP_ID = 'caption-delete';

/** Returns the ID of the entry, to remove it if the delete fails. */
export const addCaptionDeleteToUndoStack = ({
    text,
    parentSampleId,
    addReversibleAction,
    createCaption,
    deleteCaption,
    refetch
}: {
    text: string;
    parentSampleId: string;
    addReversibleAction: (action: ReversibleAction) => void;
    createCaption: (
        input: CaptionCreateInput,
        options: EditRequestOptions
    ) => Promise<CreateCaptionResponse>;
    deleteCaption: (captionId: string, options: EditRequestOptions) => Promise<void>;
    refetch: () => void | Promise<void>;
}): string => {
    const id = `caption-delete-${parentSampleId}-${Date.now()}`;
    // The ID of the caption the last undo created. It has a new ID each time.
    let createdCaptionId: string | null = null;

    const execute = async () => {
        const created = await createCaption(
            { parent_sample_id: parentSampleId, text },
            HISTORY_REQUEST
        );
        createdCaptionId = created.sample_id;
        // The caption exists again, so a failed refresh must not keep the undo in the history.
        await Promise.allSettled([refetch()]);
    };

    const redo = async () => {
        if (createdCaptionId === null) return;
        await deleteCaption(createdCaptionId, HISTORY_REQUEST);
        // The caption is gone, so a failed refresh must not keep the redo in the history.
        await Promise.allSettled([refetch()]);
    };

    addReversibleAction({
        id,
        description: 'Delete caption',
        execute,
        redo,
        timestamp: new Date(),
        groupId: CAPTION_DELETE_GROUP_ID
    });
    return id;
};
