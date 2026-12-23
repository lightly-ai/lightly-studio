import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Cuboid3dCreate } from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST, type ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import {
    addCuboidGeometryChangeToUndoStack,
    CUBOID_GEOMETRY_CHANGE_GROUP_ID
} from './addCuboidGeometryChangeToUndoStack';
import { annotationIds } from './annotationIdMap';

const previousCuboid: Cuboid3dCreate = {
    frame_id: 'lidar-top',
    px: 1,
    py: 2,
    pz: 3,
    qx: 0,
    qy: 0,
    qz: 0,
    qw: 1,
    sx: 4,
    sy: 5,
    sz: 6,
    interpolated: true
};

const nextCuboid: Cuboid3dCreate = { ...previousCuboid, px: 7, sx: 8, interpolated: false };

describe('addCuboidGeometryChangeToUndoStack', () => {
    beforeEach(() => {
        annotationIds.reset();
    });

    it('adds an undo that restores the previous geometry', async () => {
        const addReversibleAction = vi.fn();
        const restoreGeometry = vi.fn().mockResolvedValue(true);

        addCuboidGeometryChangeToUndoStack({
            annotationId: 'cuboid-1',
            previousCuboid,
            nextCuboid,
            addReversibleAction,
            restoreGeometry
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(action.description).toBe('Edit cuboid');
        expect(action.groupId).toBe(CUBOID_GEOMETRY_CHANGE_GROUP_ID);
        expect(restoreGeometry).toHaveBeenCalledWith('cuboid-1', previousCuboid, HISTORY_REQUEST);
    });

    it('rejects the undo when the restore fails, so the undo stays in the history', async () => {
        const addReversibleAction = vi.fn();

        addCuboidGeometryChangeToUndoStack({
            annotationId: 'cuboid-1',
            previousCuboid,
            nextCuboid,
            addReversibleAction,
            restoreGeometry: vi.fn().mockResolvedValue(false)
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;

        await expect(action.execute()).rejects.toThrow(
            'Failed to restore the geometry of annotation cuboid-1.'
        );
    });

    const setup = () => {
        const addReversibleAction = vi.fn();
        const restoreGeometry = vi.fn().mockResolvedValue(true);
        addCuboidGeometryChangeToUndoStack({
            annotationId: 'cuboid-1',
            previousCuboid,
            nextCuboid,
            addReversibleAction,
            restoreGeometry
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        return { action, restoreGeometry };
    };

    it('redo applies the new geometry', async () => {
        const { action, restoreGeometry } = setup();

        await action.redo!();

        expect(restoreGeometry).toHaveBeenCalledWith('cuboid-1', nextCuboid, HISTORY_REQUEST);
    });

    it('rejects the redo when applying fails, so the redo stays in the history', async () => {
        const addReversibleAction = vi.fn();
        addCuboidGeometryChangeToUndoStack({
            annotationId: 'cuboid-1',
            previousCuboid,
            nextCuboid,
            addReversibleAction,
            restoreGeometry: vi.fn().mockResolvedValue(false)
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;

        await expect(action.redo!()).rejects.toThrow();
    });

    it('undo and redo use the current annotation ID', async () => {
        const { action, restoreGeometry } = setup();
        annotationIds.replace('cuboid-1', 'new-id');

        await action.execute();
        await action.redo!();

        expect(restoreGeometry.mock.calls.map((call) => call[0])).toEqual(['new-id', 'new-id']);
    });

    it('undo, redo, undo, redo alternate', async () => {
        const { action, restoreGeometry } = setup();

        await action.execute();
        await action.redo!();
        await action.execute();
        await action.redo!();

        expect(restoreGeometry.mock.calls.map((call) => call[1])).toEqual([
            previousCuboid,
            nextCuboid,
            previousCuboid,
            nextCuboid
        ]);
    });
});
