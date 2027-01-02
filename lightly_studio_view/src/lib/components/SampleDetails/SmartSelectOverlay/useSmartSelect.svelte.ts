import { toast } from 'svelte-sonner';
import { createMutation } from '@tanstack/svelte-query';
import type { AnnotationPreview } from '#lib/api/lightly_studio_local/index.ts';
import { createInteractiveAnnotationPreviewMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { isAnnotationSourceBlocked, useSaveAnnotationPreviews } from '#lib/hooks/index.ts';
import {
    getAnnotationPreviewErrorMessage,
    pickClassName
} from '#lib/components/SampleDetails/AnnotationPreview/annotationPreview.helpers.ts';
import type { boxFromPoints } from '#lib/components/SampleDetails/useDragBox/useDragBox.helpers.ts';
import { page } from '$app/state';
import { canInferFromPoints, type SmartSelectPoint } from './SmartSelectOverlay.helpers';

type NormalizedBox = ReturnType<typeof boxFromPoints>;
type SaveAs = Parameters<
    ReturnType<typeof useSaveAnnotationPreviews>['saveAnnotationPreviews']
>[0]['saveAs'];
// One box, because the endpoint previews a single object
type SmartSelectPrompt = { points: SmartSelectPoint[] } | { boxes: [NormalizedBox] };

interface UseSmartSelectParams {
    collectionId: string;
    sampleId: string;
    saveAs: SaveAs;
    annotationClass: string | null | undefined;
    annotationSource: string | null | undefined;
    annotationSourceBlockedReason?: string | null;
    onSaved: () => void;
    /** Refreshes the shown sample after an undo or a redo of the save. */
    refetchSample: () => void;
}

// Collects point and box prompts, requests a preview for them and saves the preview.
export const useSmartSelect = (getParams: () => UseSmartSelectParams) => {
    let points = $state<SmartSelectPoint[]>([]);
    let preview = $state<AnnotationPreview | null>(null);
    let isSaving = $state(false);
    let hintedClass: string | null = null;
    // Drops responses that a newer prompt or a clear made stale.
    let sequence = 0;

    const mutation = createMutation(() => createInteractiveAnnotationPreviewMutation());
    const { saveAnnotationPreviews } = useSaveAnnotationPreviews({
        getCollectionId: () => getParams().collectionId,
        getDatasetId: () => page.params.dataset_id!,
        getRefetchSample: () => getParams().refetchSample
    });

    const infer = async (prompt: SmartSelectPrompt) => {
        const requestSequence = ++sequence;
        const { collectionId, sampleId } = getParams();
        try {
            const result = await mutation.mutateAsync({
                body: { collection_id: collectionId, sample_id: sampleId, ...prompt }
            });
            if (requestSequence === sequence) preview = result.prediction;
        } catch (error) {
            if (requestSequence !== sequence) return;
            toast.error(`Select object failed: ${getAnnotationPreviewErrorMessage(error)}`);
        }
    };

    const dropPreview = () => {
        sequence += 1;
        preview = null;
    };

    const reset = () => {
        dropPreview();
        points = [];
        hintedClass = null;
    };

    const currentSampleId = $derived(getParams().sampleId);

    // Drops the prompts and requests of a previous sample, also while a save runs.
    $effect(() => {
        void currentSampleId;
        return reset;
    });

    // Keeps the preview while a save runs, so a failed save can be retried.
    const clear = () => {
        if (!isSaving) reset();
    };

    const addPoint = (point: SmartSelectPoint, className: string | null) => {
        if (isSaving) return;
        points = [...points, point];
        // The preview no longer matches the points, even if no new request starts.
        dropPreview();
        hintedClass = className ?? hintedClass;
        if (canInferFromPoints(points)) void infer({ points });
    };

    const selectBox = (box: NormalizedBox) => {
        if (isSaving) return;
        reset();
        void infer({ boxes: [box] });
    };

    const save = async () => {
        if (!preview || isSaving) return;
        // Before isSaving is set, so a refused save leaves the overlay usable.
        if (
            isAnnotationSourceBlocked({
                annotationSourceBlockedReason: getParams().annotationSourceBlockedReason
            })
        )
            return;
        isSaving = true;
        const { sampleId, saveAs, annotationClass, annotationSource, onSaved } = getParams();
        const className = pickClassName({ selected: annotationClass, hint: hintedClass });
        try {
            await saveAnnotationPreviews({
                sampleId,
                saveAs,
                annotationSource,
                previews: [{ preview, className }],
                onPreviewSaved: reset
            });
            onSaved();
        } catch (error) {
            toast.error(
                `Could not save the annotation: ${getAnnotationPreviewErrorMessage(error)}`
            );
        } finally {
            isSaving = false;
        }
    };

    return {
        get points() {
            return points;
        },
        get preview() {
            return preview;
        },
        get canSave() {
            return preview !== null && !isSaving;
        },
        get isSaving() {
            return isSaving;
        },
        get isPending() {
            return mutation.isPending;
        },
        get needsPositivePoint() {
            return points.length > 0 && !canInferFromPoints(points);
        },
        addPoint,
        selectBox,
        clear,
        save
    };
};
