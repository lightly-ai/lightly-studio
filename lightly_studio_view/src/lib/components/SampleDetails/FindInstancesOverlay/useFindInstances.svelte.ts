import { untrack } from 'svelte';
import { toast } from 'svelte-sonner';
import { createMutation } from '@tanstack/svelte-query';
import type { AnnotationPreview } from '#lib/api/lightly_studio_local/index.ts';
import { createInstancesAnnotationPreviewMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { isAnnotationSourceBlocked, useSaveAnnotationPreviews } from '#lib/hooks/index.ts';
import { getAnnotationPreviewErrorMessage } from '#lib/components/SampleDetails/AnnotationPreview/annotationPreview.helpers.ts';
import type { boxFromPoints } from '#lib/components/SampleDetails/useDragBox/useDragBox.helpers.ts';
import { page } from '$app/state';
import { buildInstancesRequestBody, canGenerateInstances } from './FindInstancesOverlay.helpers';

type NormalizedBox = ReturnType<typeof boxFromPoints>;
type SaveAs = Parameters<
    ReturnType<typeof useSaveAnnotationPreviews>['saveAnnotationPreviews']
>[0]['saveAs'];

interface UseFindInstancesParams {
    collectionId: string;
    sampleId: string;
    prompt: string;
    saveAs: SaveAs;
    annotationClass: string | null | undefined;
    annotationSource: string | null | undefined;
    annotationSourceBlockedReason?: string | null;
    onSaved: () => void;
    /** Refreshes the shown sample after an undo or a redo of the save. */
    refetchSample: () => void;
}

// Collects a text prompt and boxes, requests previews of all matching instances and saves them.
export const useFindInstances = (getParams: () => UseFindInstancesParams) => {
    let boxes = $state<NormalizedBox[]>([]);
    let predictions = $state<AnnotationPreview[]>([]);
    let isGenerating = $state(false);
    // Set when the last search returned no instances.
    let isEmptyResult = $state(false);
    let isSaving = $state(false);
    // A clear or new prompt during a save drops the unsaved predictions once it ends.
    let isDropPending = false;
    // Drops responses that a newer prompt, box or clear made stale.
    let sequence = 0;
    let isDisposed = false;
    let previousPrompt = untrack(() => getParams().prompt.trim());

    const mutation = createMutation(() => createInstancesAnnotationPreviewMutation());
    const { saveAnnotationPreviews } = useSaveAnnotationPreviews({
        getCollectionId: () => getParams().collectionId,
        getDatasetId: () => page.params.dataset_id!,
        getRefetchSample: () => getParams().refetchSample
    });

    // Drops a running request and the empty result hint.
    const cancelSearch = () => {
        sequence += 1;
        isGenerating = false;
        isEmptyResult = false;
    };

    // With isSaveIgnored, drops the predictions right away, also while a save runs.
    const dropPredictions = ({ isSaveIgnored = false } = {}) => {
        cancelSearch();
        isDropPending = isSaving && !isSaveIgnored;
        if (isSaveIgnored || !isSaving) predictions = [];
    };

    const canSave = () =>
        predictions.length > 0 && !!getParams().annotationClass && !isSaving && !isGenerating;

    const canGenerate = () =>
        !isSaving && !isGenerating && canGenerateInstances({ prompt: getParams().prompt });

    const reset = ({ isSaveIgnored }: { isSaveIgnored: boolean }) => {
        dropPredictions({ isSaveIgnored });
        boxes = [];
    };

    const clear = () => reset({ isSaveIgnored: false });

    const currentSampleId = $derived(getParams().sampleId);
    const currentPrompt = $derived(getParams().prompt.trim());

    // Drops the boxes, requests and results of a previous sample, also while a save runs.
    $effect(() => {
        void currentSampleId;
        return () => reset({ isSaveIgnored: true });
    });

    $effect(() => () => {
        isDisposed = true;
    });

    // A new prompt starts a new search and keeps the drawn boxes.
    $effect(() => {
        const prompt = currentPrompt;
        if (prompt === previousPrompt) return;
        previousPrompt = prompt;
        untrack(() => dropPredictions());
    });

    const generate = async () => {
        const { collectionId, sampleId, prompt } = getParams();
        if (!canGenerate()) return;
        previousPrompt = prompt.trim();
        const requestSequence = ++sequence;
        isGenerating = true;
        try {
            const result = await mutation.mutateAsync({
                body: buildInstancesRequestBody({
                    collectionId,
                    sampleId,
                    prompt,
                    boxes: $state.snapshot(boxes)
                })
            });
            if (requestSequence !== sequence) return;
            predictions = result.predictions;
            isEmptyResult = predictions.length === 0;
        } catch (error) {
            if (requestSequence !== sequence) return;
            toast.error(`Find objects failed: ${getAnnotationPreviewErrorMessage(error)}`);
        } finally {
            if (requestSequence === sequence) isGenerating = false;
        }
    };

    // The results came from the previous boxes, so each box change drops them.
    const setBoxes = (nextBoxes: NormalizedBox[]) => {
        if (isSaving) return;
        dropPredictions();
        boxes = nextBoxes;
    };

    const addBox = (box: NormalizedBox) => setBoxes([...boxes, box]);

    const removeBox = (box: NormalizedBox) => setBoxes(boxes.filter((other) => other !== box));

    const clearBoxes = () => setBoxes([]);

    const filterOutPrediction = (preview: AnnotationPreview) => {
        predictions = predictions.filter((prediction) => prediction !== preview);
    };

    const removePrediction = (preview: AnnotationPreview) => {
        if (!isSaving) filterOutPrediction(preview);
    };

    const save = async () => {
        const { sampleId, saveAs, annotationClass, annotationSource, onSaved } = getParams();
        if (
            isAnnotationSourceBlocked({
                annotationSourceBlockedReason: getParams().annotationSourceBlockedReason
            })
        )
            return;
        if (!annotationClass || !canSave()) return;
        isSaving = true;
        try {
            await saveAnnotationPreviews({
                sampleId,
                saveAs,
                annotationSource,
                previews: predictions.map((preview) => ({
                    preview,
                    className: annotationClass
                })),
                onPreviewSaved: filterOutPrediction
            });
            if (!isDisposed) onSaved();
        } catch (error) {
            toast.error(
                `Could not save the annotations: ${getAnnotationPreviewErrorMessage(error)}`
            );
        } finally {
            isSaving = false;
            if (isDropPending) dropPredictions();
        }
    };

    return {
        get boxes() {
            return boxes;
        },
        get predictions() {
            return predictions;
        },
        get isGenerating() {
            return isGenerating;
        },
        get isEmptyResult() {
            return isEmptyResult;
        },
        get isSaving() {
            return isSaving;
        },
        get canSave() {
            return canSave();
        },
        get canGenerate() {
            return canGenerate();
        },
        generate,
        addBox,
        removeBox,
        clearBoxes,
        removePrediction,
        clear,
        save
    };
};
