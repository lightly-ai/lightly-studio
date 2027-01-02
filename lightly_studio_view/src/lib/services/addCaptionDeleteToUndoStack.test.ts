import { describe, it, expect, vi } from 'vitest';
import {
    addCaptionDeleteToUndoStack,
    CAPTION_DELETE_GROUP_ID
} from './addCaptionDeleteToUndoStack';
import type { CreateCaptionResponse } from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST, type ReversibleAction } from '#lib/hooks/useReversibleActions.ts';

describe('addCaptionDeleteToUndoStack', () => {
    it('should add a reversible action to the undo stack', () => {
        const addReversibleAction = vi.fn();
        const createCaption = vi.fn().mockResolvedValue({} as CreateCaptionResponse);
        const deleteCaption = vi.fn().mockResolvedValue(undefined);
        const refetch = vi.fn();

        addCaptionDeleteToUndoStack({
            text: 'A caption about a dog',
            parentSampleId: 'sample-123',
            addReversibleAction,
            createCaption,
            deleteCaption,
            refetch
        });

        expect(addReversibleAction).toHaveBeenCalledTimes(1);
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        expect(action.id).toContain('caption-delete-sample-123');
        expect(action.description).toBe('Delete caption');
        expect(action.groupId).toBe(CAPTION_DELETE_GROUP_ID);
    });

    it('should call createCaption with the original text and parentSampleId when execute is called', async () => {
        const addReversibleAction = vi.fn();
        const createCaption = vi.fn().mockResolvedValue({} as CreateCaptionResponse);
        const deleteCaption = vi.fn().mockResolvedValue(undefined);
        const refetch = vi.fn();

        addCaptionDeleteToUndoStack({
            text: 'A caption about a dog',
            parentSampleId: 'sample-123',
            addReversibleAction,
            createCaption,
            deleteCaption,
            refetch
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(createCaption).toHaveBeenCalledWith(
            {
                parent_sample_id: 'sample-123',
                text: 'A caption about a dog'
            },
            HISTORY_REQUEST
        );
        expect(refetch).toHaveBeenCalled();
    });

    it('should handle an empty caption text', async () => {
        const addReversibleAction = vi.fn();
        const createCaption = vi.fn().mockResolvedValue({} as CreateCaptionResponse);
        const deleteCaption = vi.fn().mockResolvedValue(undefined);
        const refetch = vi.fn();

        addCaptionDeleteToUndoStack({
            text: '',
            parentSampleId: 'sample-123',
            addReversibleAction,
            createCaption,
            deleteCaption,
            refetch
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(createCaption).toHaveBeenCalledWith(
            {
                parent_sample_id: 'sample-123',
                text: ''
            },
            HISTORY_REQUEST
        );
        expect(refetch).toHaveBeenCalled();
    });

    it('redo deletes the caption the undo re-created', async () => {
        const addReversibleAction = vi.fn();
        const createCaption = vi.fn().mockResolvedValue({ sample_id: 'new-1' });
        const deleteCaption = vi.fn().mockResolvedValue(undefined);
        const refetch = vi.fn();
        addCaptionDeleteToUndoStack({
            text: 'a',
            parentSampleId: 'sample-123',
            addReversibleAction,
            createCaption,
            deleteCaption,
            refetch
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;

        await action.execute();
        await action.redo!();

        expect(deleteCaption).toHaveBeenCalledExactlyOnceWith('new-1', HISTORY_REQUEST);
        expect(refetch).toHaveBeenCalledTimes(2);
    });

    it('undo, redo, undo, redo creates twice and deletes both created IDs in order', async () => {
        const addReversibleAction = vi.fn();
        const createCaption = vi
            .fn()
            .mockResolvedValueOnce({ sample_id: 'new-1' })
            .mockResolvedValueOnce({ sample_id: 'new-2' });
        const deleteCaption = vi.fn().mockResolvedValue(undefined);
        addCaptionDeleteToUndoStack({
            text: 'a',
            parentSampleId: 'sample-123',
            addReversibleAction,
            createCaption,
            deleteCaption,
            refetch: vi.fn()
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;

        await action.execute();
        await action.redo!();
        await action.execute();
        await action.redo!();

        expect(createCaption).toHaveBeenCalledTimes(2);
        expect(deleteCaption.mock.calls).toEqual([
            ['new-1', HISTORY_REQUEST],
            ['new-2', HISTORY_REQUEST]
        ]);
    });

    it('does not fail the undo when the refresh after the create fails', async () => {
        const addReversibleAction = vi.fn();
        addCaptionDeleteToUndoStack({
            text: 'A caption about a dog',
            parentSampleId: 'sample-123',
            addReversibleAction,
            createCaption: vi.fn().mockResolvedValue({ sample_id: 'c1' } as CreateCaptionResponse),
            deleteCaption: vi.fn(),
            refetch: vi.fn().mockRejectedValue(new Error('refresh failed'))
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;

        await expect(action.execute()).resolves.toBeUndefined();
    });

    it('does not fail the redo when the refresh after the delete fails', async () => {
        const addReversibleAction = vi.fn();
        addCaptionDeleteToUndoStack({
            text: 'a',
            parentSampleId: 'sample-123',
            addReversibleAction,
            createCaption: vi.fn().mockResolvedValue({ sample_id: 'c1' } as CreateCaptionResponse),
            deleteCaption: vi.fn().mockResolvedValue(undefined),
            refetch: vi
                .fn()
                .mockRejectedValueOnce(new Error('x'))
                .mockRejectedValue(new Error('refresh failed'))
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        await expect(action.redo!()).resolves.toBeUndefined();
    });
});
