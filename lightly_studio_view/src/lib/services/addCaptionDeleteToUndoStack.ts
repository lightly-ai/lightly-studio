import type { CaptionCreateInput, CreateCaptionResponse } from '$lib/api/lightly_studio_local';
import type { ReversibleAction } from '$lib/hooks/useReversibleActions';

export const CAPTION_DELETE_GROUP_ID = 'caption-delete';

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
    createCaption: (input: CaptionCreateInput) => Promise<CreateCaptionResponse>;
    deleteCaption: (captionId: string) => Promise<void>;
    refetch: () => void | Promise<void>;
}) => {
    // The ID of the caption the last undo created. It has a new ID each time.
    let createdCaptionId: string | null = null;

    const execute = async () => {
        const created = await createCaption({ parent_sample_id: parentSampleId, text });
        createdCaptionId = created.sample_id;
        // The caption exists again, so a failed refresh must not keep the undo in the history.
        await Promise.allSettled([refetch()]);
    };

    const redo = async () => {
        if (createdCaptionId === null) return;
        await deleteCaption(createdCaptionId);
        // The caption is gone, so a failed refresh must not keep the redo in the history.
        await Promise.allSettled([refetch()]);
    };

    addReversibleAction({
        id: `caption-delete-${parentSampleId}-${Date.now()}`,
        description: 'delete caption',
        execute,
        redo,
        timestamp: new Date(),
        groupId: CAPTION_DELETE_GROUP_ID
    });
};
