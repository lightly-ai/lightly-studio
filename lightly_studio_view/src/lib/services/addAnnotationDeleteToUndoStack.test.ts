import { beforeEach, describe, it, expect, vi } from 'vitest';
import { annotationIds } from './annotationIdMap';
import { addAnnotationDeleteToUndoStack } from './addAnnotationDeleteToUndoStack';
import type {
    AnnotationCollectionView,
    AnnotationLabelTable,
    AnnotationView,
    CreateAnnotationResponse
} from '$lib/api/lightly_studio_local';
import { addAnnotationLabelChangeToUndoStack } from './addAnnotationLabelChangeToUndoStack';
import type { ReversibleAction } from '$lib/hooks/useReversibleActions';

describe('addAnnotationDeleteToUndoStack', () => {
    const mockAnnotation: AnnotationView = {
        sample_id: 'annotation-123',
        parent_sample_id: 'sample-456',
        collection_id: 'collection-789',
        annotation_collection_id: 'source-collection-abc',
        annotation_type: 'object_detection',
        annotation_label: {
            annotation_label_name: 'car'
        },
        object_detection_details: {
            x: 10,
            y: 20,
            width: 100,
            height: 50
        },
        created_at: new Date()
    };

    const mockLabels: AnnotationLabelTable[] = [
        {
            annotation_label_name: 'car',
            annotation_label_id: 'label-id-car'
        },
        {
            annotation_label_name: 'person',
            annotation_label_id: 'label-id-person'
        }
    ];

    const mockSources: AnnotationCollectionView[] = [
        {
            collection_id: 'source-collection-abc',
            name: 'my-model-predictions'
        } as AnnotationCollectionView,
        {
            collection_id: 'source-collection-other',
            name: 'ground-truth'
        } as AnnotationCollectionView
    ];

    beforeEach(() => annotationIds.reset());

    it('should add a reversible action to undo stack', () => {
        const addReversibleAction = vi.fn();
        const createAnnotation = vi.fn().mockResolvedValue({} as CreateAnnotationResponse);
        const refetch = vi.fn();

        addAnnotationDeleteToUndoStack({
            annotation: mockAnnotation,
            labels: mockLabels,
            sources: mockSources,
            addReversibleAction,
            createAnnotation,
            deleteAnnotation: vi.fn(),
            refetch
        });

        expect(addReversibleAction).toHaveBeenCalledTimes(1);
        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        expect(action.id).toContain('annotation-delete-annotation-123');
        expect(action.description).toBe('delete annotation');
        expect(action.groupId).toBe('annotation-delete');
    });

    it('should call createAnnotation and refetch when execute is called', async () => {
        const addReversibleAction = vi.fn();
        const createAnnotation = vi.fn().mockResolvedValue({} as CreateAnnotationResponse);
        const refetch = vi.fn();

        addAnnotationDeleteToUndoStack({
            annotation: mockAnnotation,
            labels: mockLabels,
            sources: mockSources,
            addReversibleAction,
            createAnnotation,
            deleteAnnotation: vi.fn(),
            refetch
        });

        const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;
        await action.execute();

        expect(createAnnotation).toHaveBeenCalledWith({
            parent_sample_id: 'sample-456',
            annotation_type: 'object_detection',
            annotation_label_id: 'label-id-car',
            annotation_collection_name: 'my-model-predictions',
            x: 10,
            y: 20,
            width: 100,
            height: 50,
            segmentation_mask: undefined
        });
        expect(refetch).toHaveBeenCalled();
    });

    const executeUndo = async (refetch: () => unknown) => {
        const addReversibleAction = vi.fn();
        addAnnotationDeleteToUndoStack({
            annotation: mockAnnotation,
            labels: mockLabels,
            sources: mockSources,
            addReversibleAction,
            createAnnotation: vi.fn().mockResolvedValue({} as CreateAnnotationResponse),
            deleteAnnotation: vi.fn(),
            refetch
        });
        return (addReversibleAction.mock.calls[0][0] as ReversibleAction).execute();
    };

    it('completes the undo only after the refetch is complete', async () => {
        let finishRefetch!: () => void;
        let isComplete = false;

        const undo = executeUndo(
            () => new Promise<void>((resolve) => (finishRefetch = resolve))
        ).then(() => (isComplete = true));
        await vi.waitFor(() => expect(finishRefetch).toBeDefined());
        expect(isComplete).toBe(false);
        finishRefetch();
        await undo;

        expect(isComplete).toBe(true);
    });

    it('completes the undo when the refetch fails', async () => {
        await expect(
            executeUndo(() => Promise.reject(new Error('refetch failed')))
        ).resolves.toBeUndefined();
    });

    it('should not add action if label is not found', () => {
        const addReversibleAction = vi.fn();
        const createAnnotation = vi.fn().mockResolvedValue({} as CreateAnnotationResponse);
        const refetch = vi.fn();

        const annotationWithUnknownLabel: AnnotationView = {
            ...mockAnnotation,
            annotation_label: {
                annotation_label_name: 'unknown-label'
            }
        };

        addAnnotationDeleteToUndoStack({
            annotation: annotationWithUnknownLabel,
            labels: mockLabels,
            sources: mockSources,
            addReversibleAction,
            createAnnotation,
            deleteAnnotation: vi.fn(),
            refetch
        });

        expect(addReversibleAction).not.toHaveBeenCalled();
    });

    it('should not add action if label has no ID', () => {
        const addReversibleAction = vi.fn();
        const createAnnotation = vi.fn().mockResolvedValue({} as CreateAnnotationResponse);
        const refetch = vi.fn();

        const labelsWithoutId: AnnotationLabelTable[] = [
            {
                annotation_label_name: 'car'
            }
        ];

        addAnnotationDeleteToUndoStack({
            annotation: mockAnnotation,
            labels: labelsWithoutId,
            sources: mockSources,
            addReversibleAction,
            createAnnotation,
            deleteAnnotation: vi.fn(),
            refetch
        });

        expect(addReversibleAction).not.toHaveBeenCalled();
    });

    describe('redo', () => {
        const setup = () => {
            const addReversibleAction = vi.fn();
            const createAnnotation = vi
                .fn()
                .mockResolvedValueOnce({ sample_id: 'r1' } as CreateAnnotationResponse)
                .mockResolvedValueOnce({ sample_id: 'r2' } as CreateAnnotationResponse);
            const deleteAnnotation = vi.fn().mockResolvedValue(undefined);
            addAnnotationDeleteToUndoStack({
                annotation: mockAnnotation,
                labels: mockLabels,
                sources: mockSources,
                addReversibleAction,
                createAnnotation,
                deleteAnnotation,
                refetch: vi.fn()
            });
            return { addReversibleAction, createAnnotation, deleteAnnotation };
        };

        it('delete → undo → redo → undo → redo uses each new ID', async () => {
            const { addReversibleAction, createAnnotation, deleteAnnotation } = setup();
            const action = addReversibleAction.mock.calls[0][0] as ReversibleAction;

            await action.execute();
            expect(createAnnotation).toHaveBeenCalledTimes(1);
            await action.redo!();
            expect(deleteAnnotation).toHaveBeenLastCalledWith('r1', 'object_detection');
            await action.execute();
            expect(createAnnotation).toHaveBeenCalledTimes(2);
            await action.redo!();
            expect(deleteAnnotation).toHaveBeenLastCalledWith('r2', 'object_detection');
        });

        it('a later entry for the same annotation reads the new ID', async () => {
            const { addReversibleAction } = setup();
            const updateAnnotations = vi.fn().mockResolvedValue(undefined);
            addAnnotationLabelChangeToUndoStack({
                annotations: [mockAnnotation],
                nextLabelName: 'person',
                collectionId: 'collection-789',
                addReversibleAction,
                updateAnnotations,
                refresh: vi.fn()
            });
            const deleteAction = addReversibleAction.mock.calls[0][0] as ReversibleAction;
            const labelChange = addReversibleAction.mock.calls[1][0] as ReversibleAction;

            await deleteAction.execute();
            await labelChange.execute();

            expect(updateAnnotations).toHaveBeenCalledWith([
                expect.objectContaining({ annotation_id: 'r1' })
            ]);
        });
    });

    it('passes the restored annotation to onRestored', async () => {
        const addReversibleAction = vi.fn();
        const onRestored = vi.fn();
        addAnnotationDeleteToUndoStack({
            annotation: mockAnnotation,
            labels: mockLabels,
            sources: mockSources,
            addReversibleAction,
            createAnnotation: vi
                .fn()
                .mockResolvedValue({ sample_id: 'restored-1' } as CreateAnnotationResponse),
            deleteAnnotation: vi.fn(),
            refetch: vi.fn(),
            onRestored
        });

        await (addReversibleAction.mock.calls[0][0] as ReversibleAction).execute();

        expect(onRestored).toHaveBeenCalledWith({ sample_id: 'restored-1' });
    });
});
