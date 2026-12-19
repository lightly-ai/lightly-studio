import { describe, it, expect, vi, beforeEach } from 'vitest';
import { get } from 'svelte/store';
import type { AnnotationType, AnnotationView } from '$lib/api/lightly_studio_local';
import type { AnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';

import { useSegmentationMaskBrush } from './useSegmentationMaskBrush';
import { useGlobalStorage } from './useGlobalStorage';
import { resetPickedClassesForTests, useStickyClass } from './useStickyClass/useStickyClass';
import { HISTORY_REQUEST, useReversibleActions } from './useReversibleActions';
import {
    computeBoundingBoxFromMask,
    encodeBinaryMaskToRLE
} from '$lib/components/SampleAnnotation/utils';
import { applySegmentationMaskConstraints } from '$lib/utils/segmentationOverlap';
import { toast } from 'svelte-sonner';

const annotationLabelContext: AnnotationLabelContext = {
    isDrawing: true,
    annotationId: null,
    annotationLabel: null,
    annotationSource: null,
    lastCreatedAnnotationId: null,
    annotationType: null
};

vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    useAnnotationLabelContext: () => ({
        context: annotationLabelContext,
        setAnnotationId(id: string | null) {
            annotationLabelContext.annotationId = id;
        },

        setAnnotationLabel(label: string | null) {
            annotationLabelContext.annotationLabel = label;
        },
        setLastCreatedAnnotationId(id: string | null) {
            annotationLabelContext.lastCreatedAnnotationId = id;
        },
        setIsDrawing(value: boolean) {
            annotationLabelContext.isDrawing = value;
        },
        setAnnotationType(type: AnnotationType | null) {
            annotationLabelContext.annotationType = type;
        }
    })
}));

vi.mock('$lib/components/SampleAnnotation/utils', () => ({
    computeBoundingBoxFromMask: vi.fn(),
    encodeBinaryMaskToRLE: vi.fn(),
    getBoundingBox: vi.fn()
}));

vi.mock('$lib/utils/segmentationOverlap', () => ({
    applySegmentationMaskConstraints: vi.fn(async () => [])
}));

const createAnnotation = vi.fn();
const createLabel = vi.fn();
const deleteAnnotation = vi.fn();
const updateAnnotation = vi.fn();

vi.mock('$lib/hooks/useCreateAnnotation/useCreateAnnotation', () => ({
    useCreateAnnotation: () => ({ createAnnotation })
}));

const updateAnnotations = vi.fn();
vi.mock('$lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation', () => ({
    useUpdateAnnotationsMutation: () => ({ updateAnnotations })
}));

const createLabelState = { canCreateLabel: true };
vi.mock('$lib/hooks/useCreateLabel/useCreateLabel', async (importOriginal) => ({
    ...(await importOriginal<typeof import('$lib/hooks/useCreateLabel/useCreateLabel')>()),
    useCreateLabel: () => ({ createLabel, canCreateLabel: createLabelState.canCreateLabel })
}));

vi.mock('svelte-sonner', () => {
    return {
        toast: {
            error: vi.fn()
        }
    };
});

const bbox = { x: 1, y: 2, width: 10, height: 20 };
const rle = [1, 2, 3];
const mask = new Uint8Array(100);
const datasetId = 'd1';

const sample = { width: 100, height: 100 };

describe('useSegmentationMaskBrush', () => {
    beforeEach(() => {
        useGlobalStorage().clearReversibleActions();
        useGlobalStorage().lastAnnotationLabel.set({});
        resetPickedClassesForTests();
        annotationLabelContext.isDrawing = true;
        annotationLabelContext.annotationId = null;
        annotationLabelContext.annotationLabel = null;
        annotationLabelContext.annotationSource = null;
        annotationLabelContext.lastCreatedAnnotationId = null;
        annotationLabelContext.annotationSourceBlockedReason = null;

        vi.clearAllMocks();
        createLabelState.canCreateLabel = true;

        vi.mocked(computeBoundingBoxFromMask).mockReturnValue(bbox);
        vi.mocked(encodeBinaryMaskToRLE).mockReturnValue(rle);
        vi.mocked(applySegmentationMaskConstraints).mockResolvedValue([]);

        createAnnotation.mockResolvedValue({
            sample_id: 'new-annotation-id',
            annotation_type: 'segmentation_mask'
        });

        createLabel.mockResolvedValue({
            annotation_label_id: 'new-label-id',
            annotation_label_name: 'car'
        });
    });

    it('does nothing when not drawing', async () => {
        annotationLabelContext.isDrawing = false;

        const refetch = vi.fn();

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(mask, null, [], updateAnnotation);

        expect(createAnnotation).not.toHaveBeenCalled();
        expect(refetch).not.toHaveBeenCalled();
        expect(annotationLabelContext.isDrawing).toBe(false);
    });

    it('shows toast error when bounding box is invalid', async () => {
        vi.mocked(computeBoundingBoxFromMask).mockReturnValue(null);

        annotationLabelContext.annotationLabel = 'car';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');

        const refetch = vi.fn();

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(
            mask,
            null,
            [{ annotation_label_id: 'car-label-id', annotation_label_name: 'car' }],
            updateAnnotation
        );

        expect(toast.error).toHaveBeenCalledWith('Invalid segmentation mask');
        expect(createAnnotation).not.toHaveBeenCalled();
        expect(refetch).not.toHaveBeenCalled();
    });

    it('updates an existing annotation when selectedAnnotation is provided', async () => {
        const refetch = vi.fn();
        const updateAnnotation = vi.fn().mockResolvedValue(true);

        annotationLabelContext.annotationId = 'existing-id';

        const selectedAnnotation = {
            sample_id: 'existing-id'
        } as AnnotationView;

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(mask, selectedAnnotation, [], updateAnnotation);

        expect(updateAnnotation).toHaveBeenCalledWith({
            annotation_id: 'existing-id',
            collection_id: 'c1',
            bounding_box: bbox,
            segmentation_mask: rle
        });

        expect(createAnnotation).not.toHaveBeenCalled();
        expect(refetch).toHaveBeenCalled();
    });

    it('refetches and shows error when selected annotation is locked', async () => {
        const refetch = vi.fn();
        const updateAnnotation = vi.fn();

        const selectedAnnotation = {
            sample_id: 'locked-id'
        } as AnnotationView;

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(mask, selectedAnnotation, [], updateAnnotation, new Set(['locked-id']));

        expect(refetch).toHaveBeenCalledTimes(1);
        expect(toast.error).toHaveBeenCalledWith('This annotation is locked');
        expect(updateAnnotation).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('does not apply constraints when selected annotation is locked', async () => {
        const refetch = vi.fn();
        const updateAnnotation = vi.fn();
        const selectedAnnotation = {
            sample_id: 'locked-id'
        } as AnnotationView;

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(mask, selectedAnnotation, [], updateAnnotation, new Set(['locked-id']));

        expect(applySegmentationMaskConstraints).not.toHaveBeenCalled();
        expect(updateAnnotation).not.toHaveBeenCalled();
        expect(refetch).toHaveBeenCalledTimes(1);
    });

    it('stops before trimming other masks when the class cannot be created', async () => {
        createLabelState.canCreateLabel = false;
        const refetch = vi.fn();

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation,
            // A new class name from the dialog, which this user may not create.
            requestLabel: vi.fn().mockResolvedValue({ label: 'car' })
        });

        await expect(finishBrush(mask, null, [], updateAnnotation)).resolves.toBe(false);

        expect(toast.error).toHaveBeenCalledWith(
            'Class "car" is no longer available. Choose another class.'
        );
        expect(toast.error).toHaveBeenCalledTimes(1);
        expect(refetch).toHaveBeenCalled();
        expect(applySegmentationMaskConstraints).not.toHaveBeenCalled();
        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('waits for a loading class list before checking the class', async () => {
        createLabelState.canCreateLabel = false;
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch: vi.fn(),
            deleteAnnotation
        });

        await finishBrush(
            mask,
            null,
            Promise.resolve([{ annotation_label_id: 'label-car', annotation_label_name: 'car' }]),
            updateAnnotation
        );

        expect(toast.error).not.toHaveBeenCalled();
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'label-car' })
        );
    });

    it('shows a lookup error when the class list fails to load', async () => {
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch: vi.fn(),
            deleteAnnotation
        });

        await finishBrush(mask, null, Promise.resolve(undefined), updateAnnotation);

        expect(toast.error).toHaveBeenCalledWith(
            'Could not load annotation classes. Please try again.'
        );
        expect(applySegmentationMaskConstraints).not.toHaveBeenCalled();
        expect(createLabel).not.toHaveBeenCalled();
    });

    it('creates no class for an empty mask', async () => {
        vi.mocked(computeBoundingBoxFromMask).mockReturnValue(null);
        annotationLabelContext.annotationLabel = 'car';

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch: vi.fn(),
            deleteAnnotation
        });

        await finishBrush(mask, null, [], updateAnnotation);

        expect(createLabel).not.toHaveBeenCalled();
    });

    it('creates a new annotation using an existing label', async () => {
        const refetch = vi.fn();

        annotationLabelContext.annotationLabel = 'car';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');

        const labels = [
            {
                annotation_label_id: 'car-label-id',
                annotation_label_name: 'car'
            }
        ];

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        const isSaved = await finishBrush(mask, null, labels, updateAnnotation);

        expect(isSaved).toBe(true);

        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({
                parent_sample_id: 's1',
                annotation_type: 'segmentation_mask',
                segmentation_mask: rle,
                annotation_label_id: 'car-label-id'
            })
        );

        expect(annotationLabelContext.annotationId).toBe('new-annotation-id');
        expect(annotationLabelContext.lastCreatedAnnotationId).toBe('new-annotation-id');
        expect(refetch).toHaveBeenCalled();
    });

    it('creates the mask with the sticky class, not the context label', async () => {
        annotationLabelContext.annotationLabel = 'bobcat';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'deer');
        const labels = [
            { annotation_label_id: 'bobcat-id', annotation_label_name: 'bobcat' },
            { annotation_label_id: 'deer-id', annotation_label_name: 'deer' }
        ];

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch: vi.fn(),
            deleteAnnotation
        });

        await finishBrush(mask, null, labels, updateAnnotation);

        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'deer-id' })
        );
    });

    it('asks for a class when the stored class is not in the loaded class list', async () => {
        // Stored on an earlier visit, then deleted elsewhere.
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');
        const requestLabel = vi.fn().mockResolvedValue({ label: 'deer' });

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch: vi.fn(),
            deleteAnnotation,
            requestLabel
        });

        await finishBrush(
            mask,
            null,
            [{ annotation_label_id: 'deer-id', annotation_label_name: 'deer' }],
            updateAnnotation
        );

        expect(requestLabel).toHaveBeenCalledOnce();
        expect(createLabel).not.toHaveBeenCalled();
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'deer-id' })
        );
    });

    it('stays silent when there is no sticky class and the dialog is cancelled', async () => {
        const refetch = vi.fn();
        annotationLabelContext.annotationLabel = null;
        const requestLabel = vi.fn().mockResolvedValue(null);

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation,
            requestLabel
        });

        const isSaved = await finishBrush(mask, null, [], updateAnnotation);

        expect(isSaved).toBe(false);

        expect(toast.error).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
        expect(refetch).not.toHaveBeenCalled();
    });

    it('changes nothing on the server while the annotation source is blocked', async () => {
        annotationLabelContext.annotationSourceBlockedReason = 'Pick a source.';
        const requestLabel = vi.fn().mockResolvedValue({ label: 'car' });

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            annotations: [{ sample_id: 'other-mask' } as AnnotationView],
            refetch: vi.fn(),
            deleteAnnotation,
            requestLabel
        });

        await finishBrush(mask, null, [], updateAnnotation);

        expect(toast.error).toHaveBeenCalledWith('Pick a source.');
        expect(requestLabel).not.toHaveBeenCalled();
        expect(applySegmentationMaskConstraints).not.toHaveBeenCalled();
        expect(updateAnnotations).not.toHaveBeenCalled();
        expect(createAnnotation).not.toHaveBeenCalled();
    });

    it('still updates the selected mask while the annotation source is blocked', async () => {
        annotationLabelContext.annotationSourceBlockedReason = 'Pick a source.';
        const updateAnnotation = vi.fn().mockResolvedValue(undefined);

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch: vi.fn(),
            deleteAnnotation
        });

        await finishBrush(
            mask,
            { sample_id: 'existing-id' } as AnnotationView,
            [],
            updateAnnotation
        );

        expect(updateAnnotation).toHaveBeenCalled();
        expect(toast.error).not.toHaveBeenCalled();
    });

    it('sends annotation_collection_name from the selected source in the context', async () => {
        const refetch = vi.fn();

        annotationLabelContext.annotationLabel = 'car';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');
        annotationLabelContext.annotationSource = 'predictions';

        const labels = [{ annotation_label_id: 'car-label-id', annotation_label_name: 'car' }];

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(mask, null, labels, updateAnnotation);

        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_collection_name: 'predictions' })
        );
    });

    it('persists the label chosen via requestLabel (source is owned by the pill)', async () => {
        const refetch = vi.fn();

        annotationLabelContext.annotationLabel = null;
        // The source is chosen separately via the on-canvas pill, not the class dialog.
        annotationLabelContext.annotationSource = 'predictions';

        const requestLabel = vi.fn().mockResolvedValue({ label: 'car' });

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation,
            requestLabel
        });

        await finishBrush(mask, null, [], updateAnnotation);

        expect(annotationLabelContext.annotationLabel).toBe('car');
        // The label choice is persisted to the sticky class store, keyed by collection id.
        const { lastAnnotationLabel } = useGlobalStorage();
        expect(get(lastAnnotationLabel)['c1']).toBe('car');
        // The collection name still flows from the context source set by the pill.
        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_collection_name: 'predictions' })
        );
    });

    it('omits annotation_collection_name when no source is selected', async () => {
        const refetch = vi.fn();

        annotationLabelContext.annotationLabel = 'car';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');
        annotationLabelContext.annotationSource = null;

        const labels = [{ annotation_label_id: 'car-label-id', annotation_label_name: 'car' }];

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(mask, null, labels, updateAnnotation);

        expect(createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_collection_name: undefined })
        );
    });

    it('creates a new label with the selected name when label does not exist yet', async () => {
        const refetch = vi.fn();

        annotationLabelContext.annotationLabel = 'car';
        useStickyClass().pickClass('c1', 'car');

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(mask, null, [], updateAnnotation);

        expect(createLabel).toHaveBeenCalledWith({
            dataset_id: datasetId,
            annotation_label_name: 'car'
        });

        expect(createAnnotation).toHaveBeenCalled();
        expect(refetch).toHaveBeenCalled();
    });

    it('adds a create-annotation undo action to the stack when a new annotation is created with a brush stroke', async () => {
        const { reversibleActions } = useReversibleActions();

        annotationLabelContext.annotationLabel = 'car';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');
        const refetch = vi.fn();

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(
            mask,
            null,
            [{ annotation_label_id: 'car-label-id', annotation_label_name: 'car' }],
            updateAnnotation
        );

        const actions = get(reversibleActions);
        expect(actions).toHaveLength(1);
        expect(actions[0].groupId).toBe('annotation-create');
        expect(actions[0].description).toBe('Create annotation');
    });

    it('places create-annotation undo below stroke-update undo after a second stroke on the newly created annotation', async () => {
        const { reversibleActions } = useReversibleActions();

        annotationLabelContext.annotationLabel = 'car';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');
        const refetch = vi.fn();
        const updateAnnotation = vi.fn().mockResolvedValue(undefined);

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        // First stroke: creates the annotation (no selected annotation)
        await finishBrush(
            mask,
            null,
            [{ annotation_label_id: 'car-label-id', annotation_label_name: 'car' }],
            updateAnnotation
        );

        // Simulate the user starting a new stroke (onpointerdown sets isDrawing back to true)
        annotationLabelContext.isDrawing = true;

        // Second stroke: updates the newly created annotation
        const createdAnnotation = {
            sample_id: 'new-annotation-id',
            annotation_type: 'segmentation_mask',
            segmentation_details: {
                segmentation_mask: [1, 2, 3]
            }
        } as AnnotationView;
        await finishBrush(
            mask,
            createdAnnotation,
            [{ annotation_label_id: 'car-label-id', annotation_label_name: 'car' }],
            updateAnnotation
        );

        const actions = get(reversibleActions);
        expect(actions).toHaveLength(2);
        // Most recent action (update stroke) must be first so it is undone first
        expect(actions[0].groupId).toBe('bbox-change-annotation-details');
        // Annotation creation must be second so it is undone after all strokes are reverted
        expect(actions[1].groupId).toBe('annotation-create');
    });

    it('calls deleteAnnotation with the annotation id when the create undo action is executed', async () => {
        const { reversibleActions, undo } = useReversibleActions();

        annotationLabelContext.annotationLabel = 'car';
        useGlobalStorage().updateLastAnnotationLabel('c1', 'car');
        const refetch = vi.fn();
        deleteAnnotation.mockResolvedValue(undefined);

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(
            mask,
            null,
            [{ annotation_label_id: 'car-label-id', annotation_label_name: 'car' }],
            updateAnnotation
        );

        // After creating the annotation, annotationId is set to the new annotation's id.
        expect(annotationLabelContext.annotationId).toBe('new-annotation-id');

        await undo();

        expect(deleteAnnotation).toHaveBeenCalledWith(
            'new-annotation-id',
            'segmentation_mask',
            HISTORY_REQUEST
        );
        expect(get(reversibleActions)).toHaveLength(0);
        expect(annotationLabelContext.annotationId).toBeNull();
    });

    describe('when the save fails after other masks were trimmed', () => {
        const trimmedMask = {
            sample_id: 'other',
            annotation_type: 'segmentation_mask',
            segmentation_details: { segmentation_mask: [4, 5, 6] }
        } as AnnotationView;

        const renderBrush = () => {
            updateAnnotations.mockResolvedValue(undefined);
            vi.mocked(applySegmentationMaskConstraints).mockResolvedValue([trimmedMask]);
            const refetch = vi.fn();
            const { finishBrush } = useSegmentationMaskBrush({
                collectionId: 'c1',
                datasetId,
                sampleId: 's1',
                sample,
                refetch,
                deleteAnnotation
            });
            return { finishBrush, refetch };
        };

        const expectTrimmedMaskRestored = (refetch: ReturnType<typeof vi.fn>) => {
            expect(updateAnnotations).toHaveBeenCalledWith(
                [expect.objectContaining({ annotation_id: 'other' })],
                'c1',
                HISTORY_REQUEST
            );
            expect(refetch).toHaveBeenCalled();
        };

        it('restores them when the update fails', async () => {
            const { finishBrush, refetch } = renderBrush();
            const failingUpdate = vi.fn().mockRejectedValue(new Error('server down'));

            const isSaved = await finishBrush(
                mask,
                { sample_id: 'existing-id' } as AnnotationView,
                [],
                failingUpdate
            );

            expect(isSaved).toBe(false);
            expectTrimmedMaskRestored(refetch);
        });

        it('restores them when the create fails', async () => {
            const { finishBrush, refetch } = renderBrush();
            const serverError = new Error('server down');
            createAnnotation.mockRejectedValue(serverError);
            useGlobalStorage().updateLastAnnotationLabel('c1', 'car');

            await expect(
                finishBrush(
                    mask,
                    null,
                    [{ annotation_label_id: 'label-1', annotation_label_name: 'car' }],
                    updateAnnotation
                )
            ).rejects.toBe(serverError);

            expectTrimmedMaskRestored(refetch);
        });
    });

    it('restores trimmed masks and refetches when the update undo action is executed', async () => {
        const { undo } = useReversibleActions();
        const refetch = vi.fn();
        updateAnnotations.mockResolvedValue(undefined);
        vi.mocked(applySegmentationMaskConstraints).mockResolvedValue([
            {
                sample_id: 'other',
                annotation_type: 'segmentation_mask',
                segmentation_details: { segmentation_mask: [4, 5, 6] }
            } as AnnotationView
        ]);

        const { finishBrush } = useSegmentationMaskBrush({
            collectionId: 'c1',
            datasetId,
            sampleId: 's1',
            sample,
            refetch,
            deleteAnnotation
        });

        await finishBrush(
            mask,
            { sample_id: 'existing-id' } as AnnotationView,
            [],
            updateAnnotation
        );
        refetch.mockClear();
        updateAnnotations.mockClear();

        await undo();

        expect(updateAnnotations).toHaveBeenCalledWith(
            [expect.objectContaining({ annotation_id: 'other' })],
            'c1',
            HISTORY_REQUEST
        );
        expect(refetch).toHaveBeenCalled();
        const lastRefetchOrder = refetch.mock.invocationCallOrder.at(-1)!;
        expect(lastRefetchOrder).toBeGreaterThan(updateAnnotations.mock.invocationCallOrder[0]);
    });
});
