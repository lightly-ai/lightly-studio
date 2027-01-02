import { describe, it, expect, vi } from 'vitest';
import type { ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import type { PolygonParts } from '#lib/utils/index.ts';
import { addPolygonUpdateToUndoStack, POLYGON_EDIT_GROUP_ID } from './addPolygonUpdateToUndoStack';

const previous: PolygonParts = [
    [
        [0, 0],
        [10, 0],
        [10, 10]
    ]
];
const next: PolygonParts = [
    [
        [1, 1],
        [20, 1],
        [20, 20]
    ]
];

const setup = () => {
    const addReversibleAction = vi.fn();
    const write = vi.fn().mockResolvedValue(undefined);
    addPolygonUpdateToUndoStack({
        annotationId: 'annotation-id',
        previous,
        next,
        description: 'Add polygon part',
        addReversibleAction,
        write
    });
    const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
    return { action, write };
};

describe('addPolygonUpdateToUndoStack', () => {
    it('undo writes the previous parts', async () => {
        const { action, write } = setup();

        await action.execute();

        expect(write).toHaveBeenCalledOnce();
        expect(write).toHaveBeenCalledWith('annotation-id', previous);
    });

    it('redo writes the next parts', async () => {
        const { action, write } = setup();

        await action.redo!();

        expect(write).toHaveBeenCalledOnce();
        expect(write).toHaveBeenCalledWith('annotation-id', next);
    });

    it('entry has the description and group ID', () => {
        const { action } = setup();

        expect(action.description).toBe('Add polygon part');
        expect(action.groupId).toBe(POLYGON_EDIT_GROUP_ID);
    });
});
