import { isAnnotationSourceBlocked } from '#lib/hooks/useAnnotationTarget/annotationSourceGuard.ts';
import type { AnnotationUpdateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import {
    computeBoundingBoxFromMask,
    encodeBinaryMaskToRLE
} from '#lib/components/SampleAnnotation/utils.ts';
import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
import { useCreateAnnotation } from '#lib/hooks/useCreateAnnotation/useCreateAnnotation.ts';
import {
    AnnotationClassNotAvailableError,
    useCreateLabel
} from '#lib/hooks/useCreateLabel/useCreateLabel.ts';
import { addAnnotationUpdateToUndoStack } from '#lib/services/addAnnotationUpdateToUndoStack.ts';
import type { BoundingBox } from '#lib/types.ts';
import { toast } from 'svelte-sonner';
import { get } from 'svelte/store';
import { useGlobalStorage } from './useGlobalStorage';
import { resolveStickyClass, useStickyClass } from '#lib/hooks/useStickyClass/useStickyClass.ts';
import { addAnnotationCreateToUndoStack } from '#lib/services/addAnnotationCreateToUndoStack.ts';
import { useUpdateAnnotationsMutation } from './useUpdateAnnotationsMutation/useUpdateAnnotationsMutation';
import { applySegmentationMaskConstraints } from '#lib/utils/segmentationOverlap/index.ts';
import { restoreOverriddenSegmentationAnnotationsForUndo } from '#lib/services/restoreOverriddenSegmentationAnnotationsForUndo.ts';
import type { EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';

type LabelList = { annotation_label_id?: string; annotation_label_name?: string }[];
type SegmentationMaskRLE = ReturnType<typeof encodeBinaryMaskToRLE>;

interface ResolvedLabels {
    annotationLabelName: string | null | undefined;
    labelList: LabelList;
}

interface UpdateExistingMaskParams {
    selectedAnnotation: AnnotationView;
    bbox: BoundingBox;
    rle: SegmentationMaskRLE;
    updateAnnotation: (input: AnnotationUpdateInput, options?: EditRequestOptions) => Promise<void>;
    restoreOverriddenAnnotations: () => Promise<void>;
}

interface CreateNewMaskParams {
    label: LabelList[number] | undefined;
    annotationLabelName: string | null | undefined;
    bbox: BoundingBox;
    rle: SegmentationMaskRLE;
    restoreOverriddenAnnotations: () => Promise<void>;
}

export function useSegmentationMaskBrush({
    collectionId,
    datasetId,
    sampleId,
    sample,
    annotations = [],
    refetch,
    deleteAnnotation,
    onAnnotationCreated,
    requestLabel
}: {
    collectionId: string;
    datasetId: string;
    sampleId: string;
    sample: { width: number; height: number };
    annotations?: AnnotationView[];
    refetch: () => void;
    /** Must be a stable reference (not recreated on re-renders) to ensure undo closures
     *  call the live mutation rather than a disposed one. */
    deleteAnnotation: (
        annotationId: string,
        annotationType: string,
        options: EditRequestOptions
    ) => Promise<void>;
    onAnnotationCreated?: () => void;
    /** Called when no label is currently selected. Should show a class-picker and resolve with
     *  the chosen class, or null if the user cancelled. */
    requestLabel?: () => Promise<{ label: string } | null>;
}) {
    const { createLabel, canCreateLabel } = useCreateLabel({ getCollectionId: () => collectionId });
    const { createAnnotation } = useCreateAnnotation({ getCollectionId: () => collectionId });
    const { addReversibleAction } = useGlobalStorage();
    const { stickyClasses, pickClass } = useStickyClass();
    const {
        context: annotationLabelContext,
        setIsDrawing,
        setAnnotationLabel,
        setLastCreatedAnnotationId,
        setAnnotationId,
        setAnnotationType
    } = useAnnotationLabelContext();
    const { updateAnnotations } = useUpdateAnnotationsMutation({
        getCollectionId: () => collectionId
    });

    // Returns undefined, after showing an error, when a new annotation cannot get its class.
    // Editing an existing mask works without the class list.
    const resolveLabelList = (
        labelList: LabelList | undefined,
        annotationLabelName: string | null | undefined,
        isNewAnnotation: boolean
    ): LabelList | undefined => {
        if (!isNewAnnotation) return labelList ?? [];
        if (!labelList) {
            toast.error('Could not load annotation classes. Please try again.');
            return undefined;
        }
        const exists = labelList.some((l) => l.annotation_label_name === annotationLabelName);
        if (!exists && !canCreateLabel) {
            // Stop before trimming other masks, so they stay untouched.
            toast.error(new AnnotationClassNotAvailableError(annotationLabelName!).message);
            refetch();
            return undefined;
        }
        return labelList;
    };

    // Asks the user for a class. Returns undefined when the user does not pick one.
    const requestAnnotationLabelName = async (): Promise<string | undefined> => {
        const result = requestLabel ? await requestLabel() : null;
        if (!result?.label) return undefined;
        const annotationLabelName = result.label;
        pickClass(collectionId, annotationLabelName);
        return annotationLabelName;
    };

    // Finds the class name for the mask and waits for the class list. Returns undefined
    // when the brush stroke must stop.
    const resolveLabels = async (
        selectedAnnotation: AnnotationView | null,
        labels: LabelList | Promise<LabelList | undefined>
    ): Promise<ResolvedLabels | undefined> => {
        // Wait for a loading class list. Undefined when it failed to load: then the stored
        // class is used as is.
        const loadedLabels = await labels;
        let annotationLabelName: string | null | undefined = resolveStickyClass({
            collectionId,
            stickyClass: get(stickyClasses)[collectionId],
            classNames: loadedLabels?.map((label) => label.annotation_label_name ?? '')
        });
        if (!selectedAnnotation && !annotationLabelName) {
            annotationLabelName = await requestAnnotationLabelName();
            if (!annotationLabelName) return undefined;
        }

        const labelList = resolveLabelList(loadedLabels, annotationLabelName, !selectedAnnotation);
        if (!labelList) return undefined;
        return { annotationLabelName, labelList };
    };

    const updateExistingMask = async ({
        selectedAnnotation,
        bbox,
        rle,
        updateAnnotation,
        restoreOverriddenAnnotations
    }: UpdateExistingMaskParams): Promise<void> => {
        try {
            await updateAnnotation({
                annotation_id: selectedAnnotation.sample_id!,
                collection_id: collectionId,
                bounding_box: bbox,
                segmentation_mask: rle
            });

            setAnnotationType('segmentation_mask');
            refetch();

            addAnnotationUpdateToUndoStack({
                annotation: selectedAnnotation,
                collection_id: collectionId,
                addReversibleAction,
                updateAnnotation,
                onUndo: async () => {
                    await restoreOverriddenAnnotations();
                    refetch();
                }
            });
        } catch (error) {
            console.error('Failed to update annotation:', (error as Error).message);
        }
    };

    const createNewMask = async ({
        label,
        annotationLabelName,
        bbox,
        rle,
        restoreOverriddenAnnotations
    }: CreateNewMaskParams): Promise<void> => {
        if (!label) {
            label = await createLabel({
                dataset_id: datasetId,
                annotation_label_name: annotationLabelName!
            });
        }

        const newAnnotation = await createAnnotation({
            parent_sample_id: sampleId,
            annotation_type: 'segmentation_mask',
            x: bbox.x,
            y: bbox.y,
            width: bbox.width,
            height: bbox.height,
            segmentation_mask: rle,
            annotation_label_id: label.annotation_label_id!,
            annotation_collection_name: annotationLabelContext.annotationSource ?? undefined
        });

        addAnnotationCreateToUndoStack({
            annotation: newAnnotation,
            addReversibleAction,
            deleteAnnotation,
            refetch,
            onUndo: restoreOverriddenAnnotations,
            onDelete: () => {
                if (annotationLabelContext.annotationId === newAnnotation.sample_id) {
                    setAnnotationId(null);
                }
            }
        });

        setAnnotationType('segmentation_mask');
        setAnnotationLabel(label.annotation_label_name!);
        setAnnotationId(newAnnotation.sample_id);
        setLastCreatedAnnotationId(newAnnotation.sample_id);

        refetch();
        onAnnotationCreated?.();
    };

    const finishBrush = async (
        workingMask: Uint8Array | null,
        selectedAnnotation: AnnotationView | null,
        // A promise while the class list is still loading.
        labels: LabelList | Promise<LabelList | undefined>,
        updateAnnotation: (
            input: AnnotationUpdateInput,
            options?: EditRequestOptions
        ) => Promise<void>,
        lockedAnnotationIds?: Set<string>
    ) => {
        if (!annotationLabelContext.isDrawing || !workingMask) {
            return;
        }

        setIsDrawing(false);

        if (isAnnotationLocked(selectedAnnotation, lockedAnnotationIds)) {
            // Prevent any overlap updates or mask mutations when the selected annotation is locked.
            refetch();
            toast.error('This annotation is locked');
            return;
        }

        // Check before anything else: the constraints below trim other masks on the server.
        if (!selectedAnnotation && isAnnotationSourceBlocked(annotationLabelContext)) return;

        const resolved = await resolveLabels(selectedAnnotation, labels);
        if (!resolved) return;
        const { annotationLabelName, labelList } = resolved;
        const label = labelList.find((l) => l.annotation_label_name === annotationLabelName);

        const overriddenAnnotations = await applySegmentationMaskConstraints({
            workingMask,
            skipId: selectedAnnotation?.sample_id,
            lockedAnnotationIds,
            annotations,
            sample,
            collectionId,
            updateAnnotations
        });

        const restoreOverriddenAnnotations = async () => {
            await restoreOverriddenSegmentationAnnotationsForUndo({
                collectionId,
                overriddenAnnotations,
                labels: labelList,
                updateAnnotations: (updates, options) =>
                    updateAnnotations(updates, collectionId, options),
                createAnnotation
            });
        };

        const bbox: BoundingBox | null = computeBoundingBoxFromMask(
            workingMask,
            sample.width,
            sample.height
        );

        if (!bbox) {
            toast.error('Invalid segmentation mask');
            return;
        }

        const rle = encodeBinaryMaskToRLE(workingMask);
        if (selectedAnnotation) {
            await updateExistingMask({
                selectedAnnotation,
                bbox,
                rle,
                updateAnnotation,
                restoreOverriddenAnnotations
            });
            return;
        }

        await createNewMask({
            label,
            annotationLabelName,
            bbox,
            rle,
            restoreOverriddenAnnotations
        });
    };

    return { finishBrush };
}

function isAnnotationLocked(
    selectedAnnotation: AnnotationView | null,
    lockedAnnotationIds: Set<string> | undefined
): boolean {
    return Boolean(
        selectedAnnotation?.sample_id && lockedAnnotationIds?.has(selectedAnnotation.sample_id)
    );
}
