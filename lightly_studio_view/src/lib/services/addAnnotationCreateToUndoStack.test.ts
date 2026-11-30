import { beforeEach, describe, it, expect, vi } from 'vitest';
import { annotationIds } from './annotationIdMap';
import { addAnnotationCreateToUndoStack } from './addAnnotationCreateToUndoStack';
import type {
    AnnotationCollectionView,
    AnnotationView,
    CreateAnnotationResponse
} from '$lib/api/lightly_studio_local';
import type { ReversibleAction } from '$lib/hooks/useReversibleActions';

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
        expect(action.description).toBe('create annotation');
        expect(action.groupId).toBe('annotation-create');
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

        expect(deleteAnnotation).toHaveBeenCalledWith('annotation-123', 'object_detection');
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
        const sources = [
            { collection_id: 'source-collection-abc', name: 'my-model-predictions' }
        ] as AnnotationCollectionView[];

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
                redoWith: { createAnnotation, annotationLabelId: 'label-id-car', sources }
            });
            const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
            return { action, createAnnotation, deleteAnnotation };
        };

        it('create → undo → redo → undo uses each new ID', async () => {
            const { action, createAnnotation, deleteAnnotation } = setup();

            await action.execute();
            expect(deleteAnnotation).toHaveBeenLastCalledWith('annotation-123', 'object_detection');
            await action.redo!();
            expect(createAnnotation).toHaveBeenCalledTimes(1);
            await action.execute();
            expect(deleteAnnotation).toHaveBeenLastCalledWith('r1', 'object_detection');
            await action.redo!();
            await action.execute();
            expect(deleteAnnotation).toHaveBeenLastCalledWith('r2', 'object_detection');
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

        it('redoes with the supplied label ID for a class the annotation lists only by name', async () => {
            const addReversibleAction = vi.fn();
            const createAnnotation = vi
                .fn()
                .mockResolvedValue({ sample_id: 'r1' } as CreateAnnotationResponse);
            addAnnotationCreateToUndoStack({
                annotation: {
                    ...mockAnnotation,
                    annotation_label: { annotation_label_name: 'brand-new-class' }
                },
                addReversibleAction,
                deleteAnnotation: vi.fn(),
                refetch: vi.fn(),
                redoWith: { createAnnotation, annotationLabelId: 'label-id-new', sources }
            });

            await (addReversibleAction.mock.calls[0][0] as ReversibleAction).redo!();

            expect(createAnnotation).toHaveBeenCalledWith(
                expect.objectContaining({ annotation_label_id: 'label-id-new' })
            );
        });

        it('redo re-creates in the original source', async () => {
            const { action, createAnnotation } = setup();

            await action.redo!();

            expect(createAnnotation).toHaveBeenCalledWith(
                expect.objectContaining({
                    annotation_collection_name: 'my-model-predictions',
                    annotation_label_id: 'label-id-car'
                })
            );
        });
    });
});
