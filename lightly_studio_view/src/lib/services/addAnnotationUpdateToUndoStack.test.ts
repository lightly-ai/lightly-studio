import { beforeEach, describe, it, expect, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { addAnnotationUpdateToUndoStack } from './addAnnotationUpdateToUndoStack';
import { annotationIds } from './annotationIdMap';
import { get } from 'svelte/store';
import {
    HISTORY_REQUEST,
    useReversibleActions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';

vi.mock('#lib/components/SampleAnnotation/utils.ts', () => ({
    getBoundingBox: vi.fn(() => ({ x: 1, y: 2, width: 3, height: 4 }))
}));

describe('addAnnotationUpdateToUndoStack', () => {
    const annotation = {
        sample_id: 'annotation-id',
        parent_sample_id: 'parent-sample-id',
        annotation_collection_id: 'collection-1',
        annotation_type: 'segmentation_mask',
        annotation_label: {
            annotation_label_name: 'car'
        },
        segmentation_details: {
            x: 1,
            y: 2,
            width: 3,
            height: 4,
            segmentation_mask: [1, 0, 2]
        },
        created_at: new Date(),
        tags: []
    } as AnnotationView;

    beforeEach(() => {
        annotationIds.reset();
    });

    it('adds undo action and reverts annotation update', async () => {
        const addReversibleAction = vi.fn();
        const updateAnnotation = vi.fn().mockResolvedValue(undefined);

        addAnnotationUpdateToUndoStack({
            annotation,
            collection_id: 'collection-id',
            addReversibleAction,
            updateAnnotation
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(updateAnnotation).toHaveBeenCalledWith(
            {
                annotation_id: 'annotation-id',
                collection_id: 'collection-id',
                bounding_box: { x: 1, y: 2, width: 3, height: 4 },
                segmentation_mask: [1, 0, 2]
            },
            HISTORY_REQUEST
        );
    });

    it('runs optional onUndo callback after restoring annotation', async () => {
        const addReversibleAction = vi.fn();
        const updateAnnotation = vi.fn().mockResolvedValue(undefined);
        const onUndo = vi.fn().mockResolvedValue(undefined);

        addAnnotationUpdateToUndoStack({
            annotation,
            collection_id: 'collection-id',
            addReversibleAction,
            updateAnnotation,
            onUndo
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(onUndo).toHaveBeenCalledTimes(1);
        expect(updateAnnotation.mock.invocationCallOrder[0]).toBeLessThan(
            onUndo.mock.invocationCallOrder[0]
        );
    });

    const nextBoundingBox = { x: 10, y: 20, width: 30, height: 40 };

    const setup = () => {
        const addReversibleAction = vi.fn();
        const updateAnnotation = vi.fn().mockResolvedValue(undefined);
        addAnnotationUpdateToUndoStack({
            annotation,
            collection_id: 'collection-id',
            addReversibleAction,
            updateAnnotation,
            next: { boundingBox: nextBoundingBox, segmentationMask: [5, 5] }
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        return { action, updateAnnotation };
    };

    it('uses descriptions without an undo prefix', () => {
        const { action } = setup();

        expect(action.description).toBe('Edit annotation');
    });

    it('redo applies the new box', async () => {
        const { action, updateAnnotation } = setup();

        await action.redo!();

        expect(updateAnnotation).toHaveBeenCalledWith(
            {
                annotation_id: 'annotation-id',
                collection_id: 'collection-id',
                bounding_box: nextBoundingBox,
                segmentation_mask: [5, 5]
            },
            HISTORY_REQUEST
        );
    });

    it('undo and redo use the current annotation ID', async () => {
        const { action, updateAnnotation } = setup();
        annotationIds.replace('annotation-id', 'new-id');

        await action.execute();
        await action.redo!();

        expect(updateAnnotation.mock.calls.map((call) => call[0].annotation_id)).toEqual([
            'new-id',
            'new-id'
        ]);
    });

    it('undo, redo, undo, redo alternate', async () => {
        const { action, updateAnnotation } = setup();

        await action.execute();
        await action.redo!();
        await action.execute();
        await action.redo!();

        expect(updateAnnotation.mock.calls.map((call) => call[0].bounding_box)).toEqual([
            { x: 1, y: 2, width: 3, height: 4 },
            nextBoundingBox,
            { x: 1, y: 2, width: 3, height: 4 },
            nextBoundingBox
        ]);
    });

    it('has no redo without next', () => {
        const addReversibleAction = vi.fn();

        addAnnotationUpdateToUndoStack({
            annotation,
            collection_id: 'collection-id',
            addReversibleAction,
            updateAnnotation: vi.fn()
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        expect(action.redo).toBeUndefined();
    });

    it('keeps the entry on its stack when the update of an undo or redo rejects', async () => {
        const storage = useReversibleActions();
        storage.clearReversibleActions();
        const updateAnnotation = vi.fn().mockResolvedValue(undefined);
        addAnnotationUpdateToUndoStack({
            annotation,
            collection_id: 'collection-id',
            addReversibleAction: storage.addReversibleAction,
            updateAnnotation,
            next: { boundingBox: { x: 5, y: 6, width: 7, height: 8 } }
        });

        updateAnnotation.mockRejectedValueOnce(new Error('boom'));
        await expect(storage.undo()).rejects.toThrow('boom');
        expect(get(storage.reversibleActions)).toHaveLength(1);
        expect(get(storage.redoableActions)).toHaveLength(0);

        await storage.undo();
        updateAnnotation.mockRejectedValueOnce(new Error('boom'));
        await expect(storage.redo()).rejects.toThrow('boom');
        expect(get(storage.redoableActions)).toHaveLength(1);
        expect(get(storage.reversibleActions)).toHaveLength(0);
        storage.clearReversibleActions();
    });
});
