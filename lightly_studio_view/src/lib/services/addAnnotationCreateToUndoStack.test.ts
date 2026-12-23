import { beforeEach, describe, it, expect, vi } from 'vitest';
import { annotationIds } from './annotationIdMap';
import { addAnnotationCreateToUndoStack } from './addAnnotationCreateToUndoStack';
import type {
    AnnotationCreateInput,
    AnnotationView,
    CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST, type ReversibleAction } from '#lib/hooks/useReversibleActions.ts';

describe('addAnnotationCreateToUndoStack', () => {
    beforeEach(() => annotationIds.reset());

    const mockAnnotation: AnnotationView = {
        sample_id: 'annotation-123',
        parent_sample_id: 'sample-456',
        collection_id: 'collection-789',
        annotation_type: 'object_detection',
        annotation_label: {
            annotation_label_name: 'car'
        },
        annotation_collection_id: 'source-collection-abc',
        created_at: new Date()
    };

    it('should add a reversible action to undo stack', () => {
        const addReversibleAction = vi.fn();
        const deleteAnnotation = vi.fn().mockResolvedValue(undefined);
        const refetch = vi.fn();

        addAnnotationCreateToUndoStack({
            annotation: mockAnnotation,
            addReversibleAction,
            deleteAnnotation,
            refetch
        });

        expect(addReversibleAction).toHaveBeenCalledTimes(1);
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        expect(action.id).toContain('annotation-create-annotation-123');
        expect(action.description).toBe('Create annotation');
        expect(action.groupId).toBe('annotation-create');
    });

    it('adds the entry to the given undo group', () => {
        const addReversibleAction = vi.fn();

        addAnnotationCreateToUndoStack({
            annotation: mockAnnotation,
            addReversibleAction,
            deleteAnnotation: vi.fn(),
            refetch: vi.fn(),
            groupId: 'annotation-duplicate'
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        expect(action.groupId).toBe('annotation-duplicate');
    });

    it('should call deleteAnnotation and refetch when execute is called', async () => {
        const addReversibleAction = vi.fn();
        const deleteAnnotation = vi.fn().mockResolvedValue(undefined);
        const refetch = vi.fn();

        addAnnotationCreateToUndoStack({
            annotation: mockAnnotation,
            addReversibleAction,
            deleteAnnotation,
            refetch
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(deleteAnnotation).toHaveBeenCalledWith(
            'annotation-123',
            'object_detection',
            HISTORY_REQUEST
        );
        expect(refetch).toHaveBeenCalled();
    });

    it('should execute optional onUndo callback before refetch', async () => {
        const addReversibleAction = vi.fn();
        const deleteAnnotation = vi.fn().mockResolvedValue(undefined);
        const refetch = vi.fn();
        const onUndo = vi.fn().mockResolvedValue(undefined);

        addAnnotationCreateToUndoStack({
            annotation: mockAnnotation,
            addReversibleAction,
            deleteAnnotation,
            refetch,
            onUndo
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(onUndo).toHaveBeenCalledTimes(1);
        expect(refetch).toHaveBeenCalledTimes(1);
        expect(onUndo.mock.invocationCallOrder[0]).toBeLessThan(
            refetch.mock.invocationCallOrder[0]
        );
    });

    describe('redo', () => {
        const input: AnnotationCreateInput = {
            parent_sample_id: 'sample-456',
            annotation_type: 'object_detection',
            annotation_label_id: 'label-id-car',
            annotation_collection_name: 'a-source-created-by-this-call',
            x: 1,
            y: 2,
            width: 3,
            height: 4
        };

        const setup = () => {
            const addReversibleAction = vi.fn();
            const createAnnotation = vi
                .fn()
                .mockResolvedValueOnce({ sample_id: 'r1' } as CreateAnnotationResponse)
                .mockResolvedValueOnce({ sample_id: 'r2' } as CreateAnnotationResponse);
            const deleteAnnotation = vi.fn().mockResolvedValue(undefined);
            addAnnotationCreateToUndoStack({
                annotation: mockAnnotation,
                addReversibleAction,
                deleteAnnotation,
                refetch: vi.fn(),
                redoWith: { createAnnotation, input }
            });
            const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
            return { action, createAnnotation, deleteAnnotation };
        };

        it('create → undo → redo → undo uses each new ID', async () => {
            const { action, createAnnotation, deleteAnnotation } = setup();

            await action.execute();
            expect(deleteAnnotation).toHaveBeenLastCalledWith(
                'annotation-123',
                'object_detection',
                HISTORY_REQUEST
            );
            await action.redo!();
            expect(createAnnotation).toHaveBeenCalledTimes(1);
            await action.execute();
            expect(deleteAnnotation).toHaveBeenLastCalledWith(
                'r1',
                'object_detection',
                HISTORY_REQUEST
            );
            await action.redo!();
            await action.execute();
            expect(deleteAnnotation).toHaveBeenLastCalledWith(
                'r2',
                'object_detection',
                HISTORY_REQUEST
            );
        });

        it('has no redo without redoWith', () => {
            const addReversibleAction = vi.fn();

            addAnnotationCreateToUndoStack({
                annotation: mockAnnotation,
                addReversibleAction,
                deleteAnnotation: vi.fn(),
                refetch: vi.fn()
            });

            expect((addReversibleAction.mock.calls[0][0] as ReversibleAction).redo).toBeUndefined();
        });

        it('redo replays the input of the create, including a source no list holds', async () => {
            const { action, createAnnotation } = setup();

            await action.redo!();

            expect(createAnnotation).toHaveBeenCalledWith(input, HISTORY_REQUEST);
        });
    });
});
