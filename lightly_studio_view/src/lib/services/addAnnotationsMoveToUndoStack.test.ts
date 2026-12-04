import { beforeEach, describe, expect, it, vi } from 'vitest';
import { annotationIds } from './annotationIdMap';
import { HISTORY_REQUEST, type ReversibleAction } from '$lib/hooks/useReversibleActions';
import {
    ANNOTATIONS_MOVE_GROUP_ID,
    addAnnotationsMoveToUndoStack
} from './addAnnotationsMoveToUndoStack';

beforeEach(() => annotationIds.reset());

const setup = (addedTag: { add: () => Promise<void>; remove: () => Promise<void> } | null) => {
    const actions: ReversibleAction[] = [];
    const moveAnnotationsToSource = vi.fn();
    const refetch = vi.fn();
    addAnnotationsMoveToUndoStack({
        originalIds: ['original-1', 'original-2'],
        copyIds: ['copy-1', 'copy-2'],
        originalSourceId: 'predictions',
        targetSourceId: 'gt',
        addedTag,
        addReversibleAction: (action) => actions.push(action),
        moveAnnotationsToSource,
        refetch
    });
    return { action: actions[0], moveAnnotationsToSource, refetch };
};

const createAddedTag = () => ({
    add: vi.fn().mockResolvedValue(undefined),
    remove: vi.fn().mockResolvedValue(undefined)
});

describe('addAnnotationsMoveToUndoStack', () => {
    it('moves the copies back and maps the original IDs to the moved-back annotations', async () => {
        const { action, moveAnnotationsToSource, refetch } = setup(null);
        moveAnnotationsToSource.mockResolvedValue(['restored-1', 'restored-2']);
        expect(action.groupId).toBe(ANNOTATIONS_MOVE_GROUP_ID);

        await action.execute();

        expect(moveAnnotationsToSource).toHaveBeenCalledExactlyOnceWith(
            ['copy-1', 'copy-2'],
            'predictions',
            HISTORY_REQUEST
        );
        expect(annotationIds.resolve('original-1')).toBe('restored-1');
        expect(annotationIds.resolve('original-2')).toBe('restored-2');
        expect(refetch).toHaveBeenCalledOnce();
    });

    it('moves the moved-back annotations again on redo', async () => {
        const { action, moveAnnotationsToSource } = setup(null);
        moveAnnotationsToSource
            .mockResolvedValueOnce(['restored-1', 'restored-2'])
            .mockResolvedValueOnce(['copy-3', 'copy-4']);

        await action.execute();
        await action.redo?.();

        expect(moveAnnotationsToSource).toHaveBeenLastCalledWith(
            ['restored-1', 'restored-2'],
            'gt',
            HISTORY_REQUEST
        );
        expect(annotationIds.resolve('copy-1')).toBe('copy-3');
        expect(annotationIds.resolve('copy-2')).toBe('copy-4');
    });

    it('removes the added tag after the move back, and adds it again on redo', async () => {
        const addedTag = createAddedTag();
        const { action, moveAnnotationsToSource } = setup(addedTag);
        moveAnnotationsToSource.mockResolvedValue(['moved-1', 'moved-2']);

        await action.execute();

        expect(addedTag.remove).toHaveBeenCalledOnce();
        expect(moveAnnotationsToSource.mock.invocationCallOrder[0]).toBeLessThan(
            addedTag.remove.mock.invocationCallOrder[0]
        );

        await action.redo?.();

        expect(addedTag.add).toHaveBeenCalledOnce();
    });

    it('keeps the tag when the move back fails', async () => {
        const addedTag = createAddedTag();
        const { action, moveAnnotationsToSource, refetch } = setup(addedTag);
        moveAnnotationsToSource.mockRejectedValue(new Error('offline'));

        await expect(action.execute()).rejects.toThrow('offline');

        expect(addedTag.remove).not.toHaveBeenCalled();
        expect(refetch).not.toHaveBeenCalled();
    });
});
