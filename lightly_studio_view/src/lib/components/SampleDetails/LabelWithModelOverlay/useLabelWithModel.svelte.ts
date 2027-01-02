import { untrack } from 'svelte';
import { toast } from 'svelte-sonner';
import { createMutation } from '@tanstack/svelte-query';
import type { ModelAnnotationPreview } from '#lib/api/lightly_studio_local/index.ts';
import { createModelAnnotationPreviewMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { isAnnotationSourceBlocked, useSaveAnnotationPreviews } from '#lib/hooks/index.ts';
import { getAnnotationPreviewErrorMessage } from '#lib/components/SampleDetails/AnnotationPreview/annotationPreview.helpers.ts';
import { page } from '$app/state';

type SaveAs = Parameters<
    ReturnType<typeof useSaveAnnotationPreviews>['saveAnnotationPreviews']
>[0]['saveAs'];

interface UseLabelWithModelParams {
    collectionId: string;
    sampleId: string;
    modelId: string | null;
    threshold: number;
    saveAs: SaveAs;
    annotationSource: string | null | undefined;
    annotationSourceBlockedReason?: string | null;
    onSaved: () => void;
    /** Refreshes the shown sample after an undo or a redo of the save. */
    refetchSample: () => void;
}

interface UseLabelWithModelReturn {
    readonly predictions: ModelAnnotationPreview[];
    readonly isGenerating: boolean;
    readonly isEmptyResult: boolean;
    readonly isSaving: boolean;
    readonly canSave: boolean;
    readonly canGenerate: boolean;
    generate: () => Promise<void>;
    removePrediction: (preview: ModelAnnotationPreview) => void;
    clear: () => void;
    save: () => Promise<void>;
}

// Runs a model on the sample, keeps its previews until the user saves or deletes them.
export const useLabelWithModel = (
    getParams: () => UseLabelWithModelParams
): UseLabelWithModelReturn => {
    let predictions = $state<ModelAnnotationPreview[]>([]);
    let isGenerating = $state(false);
    // Set when the last run returned no objects.
    let isEmptyResult = $state(false);
    let isSaving = $state(false);
    // A clear, a new model or a new threshold during a save drops the unsaved predictions once
    // it ends.
    let isDropPending = false;
    // Drops responses that a newer run or clear made stale.
    let sequence = 0;
    let isDisposed = false;
    let previousModelId = untrack(() => getParams().modelId);
    let previousThreshold = untrack(() => getParams().threshold);

    const mutation = createMutation(() => createModelAnnotationPreviewMutation());
    const { saveAnnotationPreviews } = useSaveAnnotationPreviews({
        getCollectionId: () => getParams().collectionId,
        getDatasetId: () => page.params.dataset_id!,
        getRefetchSample: () => getParams().refetchSample
    });

    const cancelRun = () => {
        sequence += 1;
        isGenerating = false;
        isEmptyResult = false;
    };

    // With isSaveIgnored, drops the predictions right away, also while a save runs.
    const dropPredictions = ({ isSaveIgnored = false } = {}) => {
        cancelRun();
        isDropPending = isSaving && !isSaveIgnored;
        if (isSaveIgnored || !isSaving) predictions = [];
    };

    const canSave = () => predictions.length > 0 && !isSaving && !isGenerating;
    const canGenerate = () => !isSaving && !isGenerating && !!getParams().modelId;

    const clear = () => dropPredictions();

    const currentSampleId = $derived(getParams().sampleId);
    const currentModelId = $derived(getParams().modelId);
    const currentThreshold = $derived(getParams().threshold);

    // Drops the results of a previous sample, also while a save runs.
    $effect(() => {
        void currentSampleId;
        return () => dropPredictions({ isSaveIgnored: true });
    });

    // The previews of another model or threshold do not match the controls.
    $effect(() => {
        const modelId = currentModelId;
        const threshold = currentThreshold;
        if (modelId === previousModelId && threshold === previousThreshold) return;
        previousModelId = modelId;
        previousThreshold = threshold;
        untrack(() => dropPredictions());
    });

    $effect(() => () => {
        isDisposed = true;
    });

    const generate = async () => {
        const { collectionId, sampleId, modelId, threshold } = getParams();
        if (!modelId || !canGenerate()) return;
        const requestSequence = ++sequence;
        isGenerating = true;
        isEmptyResult = false;
        try {
            const result = await mutation.mutateAsync({
                body: {
                    collection_id: collectionId,
                    sample_id: sampleId,
                    model_id: modelId,
                    threshold
                }
            });
            if (requestSequence !== sequence) return;
            predictions = result.predictions;
            isEmptyResult = predictions.length === 0;
        } catch (error) {
            if (requestSequence !== sequence) return;
            toast.error(`Could not label the image: ${getAnnotationPreviewErrorMessage(error)}`);
        } finally {
            if (requestSequence === sequence) isGenerating = false;
        }
    };

    const filterOutPrediction = (preview: ModelAnnotationPreview) => {
        predictions = predictions.filter((prediction) => prediction !== preview);
    };

    const removePrediction = (preview: ModelAnnotationPreview) => {
        if (!isSaving) filterOutPrediction(preview);
    };

    const save = async () => {
        const { sampleId, saveAs, annotationSource, annotationSourceBlockedReason, onSaved } =
            getParams();
        if (isAnnotationSourceBlocked({ annotationSourceBlockedReason })) return;
        if (!canSave()) return;
        isSaving = true;
        try {
            await saveAnnotationPreviews({
                sampleId,
                saveAs,
                annotationSource,
                previews: predictions.map((preview) => ({
                    preview,
                    className: preview.class_name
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
        removePrediction,
        clear,
        save
    };
};
