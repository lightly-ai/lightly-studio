import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationCreateInput } from '$lib/api/lightly_studio_local';
import { HISTORY_REQUEST, type ReversibleAction } from '$lib/hooks/useReversibleActions';
import { annotationIds } from './annotationIdMap';
import { addAnnotationsCreateToUndoStack } from './addAnnotationsCreateToUndoStack';

const makeInput = (x: number): AnnotationCreateInput => ({
    parent_sample_id: 'sample-1',
    annotation_type: 'segmentation_mask',
    annotation_label_id: 'label-1',
    x,
    y: 0,
    width: 1,
    height: 1,
    segmentation_mask: [x, 1]
});

const created = [
    {
        annotation: { sample_id: 'a1', annotation_type: 'segmentation_mask' as const },
        input: makeInput(1)
    },
    {
        annotation: { sample_id: 'a2', annotation_type: 'segmentation_mask' as const },
        input: makeInput(2)
    }
];

const setup = () => {
    const addReversibleAction = vi.fn();
    const deleteAnnotation = vi.fn().mockResolvedValue(undefined);
    const createAnnotation = vi
        .fn()
        .mockResolvedValueOnce({ sample_id: 'r1' })
        .mockResolvedValueOnce({ sample_id: 'r2' });
    const refetch = vi.fn();
    addAnnotationsCreateToUndoStack({
        created,
        addReversibleAction,
        deleteAnnotation,
        createAnnotation,
        refetch,
        description: 'Smart select'
    });
    const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
    return { addReversibleAction, action, deleteAnnotation, createAnnotation, refetch };
};

describe('addAnnotationsCreateToUndoStack', () => {
    beforeEach(() => annotationIds.reset());

    it('adds one redoable entry for all the annotations', () => {
        const { addReversibleAction, action } = setup();

        expect(addReversibleAction).toHaveBeenCalledTimes(1);
        expect(action.description).toBe('Smart select');
        expect(action.groupId).toBe('annotation-create');
        expect(action.redo).toBeDefined();
    });

    it('deletes every annotation on undo and refreshes once', async () => {
        const { action, deleteAnnotation, refetch } = setup();

        await action.execute();

        expect(deleteAnnotation.mock.calls).toEqual([
            ['a1', 'segmentation_mask', HISTORY_REQUEST],
            ['a2', 'segmentation_mask', HISTORY_REQUEST]
        ]);
        expect(refetch).toHaveBeenCalledTimes(1);
    });

    it('re-creates every annotation on redo and deletes the new IDs on the next undo', async () => {
        const { action, deleteAnnotation, createAnnotation } = setup();

        await action.execute();
        await action.redo!();
        deleteAnnotation.mockClear();
        await action.execute();

        expect(createAnnotation.mock.calls).toEqual([
            [makeInput(1), HISTORY_REQUEST],
            [makeInput(2), HISTORY_REQUEST]
        ]);
        expect(deleteAnnotation.mock.calls.map(([id]) => id)).toEqual(['r1', 'r2']);
    });

    it('deletes only the remaining annotations when an undo is retried after a failure', async () => {
        const { action, deleteAnnotation } = setup();
        deleteAnnotation
            .mockResolvedValueOnce(undefined)
            .mockRejectedValueOnce(new Error('network'));

        await expect(action.execute()).rejects.toThrow('network');
        deleteAnnotation.mockClear();
        await action.execute();

        expect(deleteAnnotation.mock.calls.map(([id]) => id)).toEqual(['a2']);
    });

    it('re-creates only the missing annotations when a redo is retried after a failure', async () => {
        const { action, createAnnotation } = setup();
        await action.execute();
        createAnnotation.mockReset();
        createAnnotation
            .mockResolvedValueOnce({ sample_id: 'r1' })
            .mockRejectedValueOnce(new Error('network'))
            .mockResolvedValueOnce({ sample_id: 'r2' });

        await expect(action.redo!()).rejects.toThrow('network');
        await action.redo!();

        expect(createAnnotation.mock.calls.map(([input]) => input)).toEqual([
            makeInput(1),
            makeInput(2),
            makeInput(2)
        ]);
    });
});
