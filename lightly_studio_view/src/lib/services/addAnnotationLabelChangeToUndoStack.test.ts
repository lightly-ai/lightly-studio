import { beforeEach, describe, it, expect, vi } from 'vitest';
import { addAnnotationLabelChangeToUndoStack } from './addAnnotationLabelChangeToUndoStack';
import { HISTORY_REQUEST, type ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from './annotationIdMap';

describe('addAnnotationLabelChangeToUndoStack', () => {
    beforeEach(() => {
        annotationIds.reset();
    });

    const mockAnnotations = [
        {
            sample_id: 'annotation-1',
            annotation_label: { annotation_label_name: 'car' }
        },
        {
            sample_id: 'annotation-2',
            annotation_label: { annotation_label_name: 'truck' }
        }
    ];

    it('should add a reversible action to undo stack', () => {
        const addReversibleAction = vi.fn();
        const updateAnnotations = vi.fn().mockResolvedValue(undefined);
        const refresh = vi.fn();

        addAnnotationLabelChangeToUndoStack({
            annotations: mockAnnotations,
            nextLabelName: 'bus',
            collectionId: 'collection-123',
            addReversibleAction,
            updateAnnotations,
            refresh
        });

        expect(addReversibleAction).toHaveBeenCalledTimes(1);
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        expect(action.id).toContain('annotation-label-change');
        expect(action.description).toBe('Change annotation class of 2 annotations');
        expect(action.groupId).toBe('annotation-label-change');
    });

    it('should use singular form for single annotation', () => {
        const addReversibleAction = vi.fn();
        const updateAnnotations = vi.fn().mockResolvedValue(undefined);
        const refresh = vi.fn();

        addAnnotationLabelChangeToUndoStack({
            annotations: [mockAnnotations[0]],
            nextLabelName: 'bus',
            collectionId: 'collection-123',
            addReversibleAction,
            updateAnnotations,
            refresh
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        expect(action.description).toBe('Change annotation class');
    });

    it('should call updateAnnotations with previous labels and refresh when executed', async () => {
        const addReversibleAction = vi.fn();
        const updateAnnotations = vi.fn().mockResolvedValue(undefined);
        const refresh = vi.fn();

        addAnnotationLabelChangeToUndoStack({
            annotations: mockAnnotations,
            nextLabelName: 'bus',
            collectionId: 'collection-123',
            addReversibleAction,
            updateAnnotations,
            refresh
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(updateAnnotations).toHaveBeenCalledWith(
            [
                {
                    annotation_id: 'annotation-1',
                    label_name: 'car',
                    collection_id: 'collection-123'
                },
                {
                    annotation_id: 'annotation-2',
                    label_name: 'truck',
                    collection_id: 'collection-123'
                }
            ],
            HISTORY_REQUEST
        );
        expect(refresh).toHaveBeenCalled();
    });

    const setup = () => {
        const addReversibleAction = vi.fn();
        const updateAnnotations = vi.fn().mockResolvedValue(undefined);
        const refresh = vi.fn();
        addAnnotationLabelChangeToUndoStack({
            annotations: mockAnnotations,
            nextLabelName: 'bus',
            collectionId: 'collection-123',
            addReversibleAction,
            updateAnnotations,
            refresh
        });
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        return { action, updateAnnotations, refresh };
    };

    it('redo applies the new label', async () => {
        const { action, updateAnnotations, refresh } = setup();

        await action.redo!();

        expect(updateAnnotations).toHaveBeenCalledWith(
            [
                {
                    annotation_id: 'annotation-1',
                    label_name: 'bus',
                    collection_id: 'collection-123'
                },
                {
                    annotation_id: 'annotation-2',
                    label_name: 'bus',
                    collection_id: 'collection-123'
                }
            ],
            HISTORY_REQUEST
        );
        expect(refresh).toHaveBeenCalled();
    });

    it('undo and redo use the current annotation ID', async () => {
        const { action, updateAnnotations } = setup();
        annotationIds.replace('annotation-1', 'new-id');

        await action.execute();
        await action.redo!();

        for (const call of updateAnnotations.mock.calls) {
            expect(call[0].map((input: { annotation_id: string }) => input.annotation_id)).toEqual([
                'new-id',
                'annotation-2'
            ]);
        }
    });

    it('undo, redo, undo, redo alternate', async () => {
        const { action, updateAnnotations } = setup();

        await action.execute();
        await action.redo!();
        await action.execute();
        await action.redo!();

        const labels = updateAnnotations.mock.calls.map((call) => call[0][0].label_name);
        expect(labels).toEqual(['car', 'bus', 'car', 'bus']);
    });
});
