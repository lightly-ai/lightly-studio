import { get } from 'svelte/store';
import type { AnnotationCreateInput } from '#lib/api/lightly_studio_local/index.ts';
import { useCreateAnnotation, useDeleteAnnotation, useGlobalStorage } from '#lib/hooks/index.ts';
import { addAnnotationsCreateToUndoStack } from '#lib/services/index.ts';
import { useLabelIds } from './useLabelIds';
import { previewToCreateInput } from './useSaveAnnotationPreviews.helpers';

type SavablePreview = Parameters<typeof previewToCreateInput>[0]['preview'];
type UndoStackParams = Parameters<typeof addAnnotationsCreateToUndoStack>[0];
type CreatedAnnotation = UndoStackParams['created'][number];

interface SaveAnnotationPreviewsParams<P extends SavablePreview> {
    sampleId: string;
    saveAs: Parameters<typeof previewToCreateInput>[0]['saveAs'];
    annotationSource: string | null | undefined;
    previews: { preview: P; className: string }[];
    onPreviewSaved: (preview: P) => void;
}

interface UseSaveAnnotationPreviewsParams {
    getCollectionId: () => string;
    getDatasetId: () => string;
    /** Returns the refresh of the shown sample, which an undo and a redo call. */
    getRefetchSample: () => () => void;
}

// Saves accepted previews and reports each saved one, so a retry after a failure only has to
// submit the previews that are left.
export const useSaveAnnotationPreviews = ({
    getCollectionId,
    getDatasetId,
    getRefetchSample
}: UseSaveAnnotationPreviewsParams) => {
    const { createAnnotation, refetch } = useCreateAnnotation({ getCollectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId });
    const { addReversibleAction, getHistoryGeneration, reversibleActions } = useGlobalStorage();
    const { getLabelIds } = useLabelIds({ getCollectionId, getDatasetId });

    const addSaveToUndoStack = (
        created: CreatedAnnotation[],
        undoStackBefore: UndoStackParams['undoStackBefore']
    ) => {
        if (created.length === 0) return;
        const refetchSample = getRefetchSample();
        addAnnotationsCreateToUndoStack({
            created,
            undoStackBefore,
            addReversibleAction,
            // TODO(Michal, 12/2026): The undo deletes the saved annotations outside the mask edit
            // store. A stroke before the next reload can trim a deleted mask, and the store then
            // takes its failure path. To send the deletes through the store, queue all of them in
            // one `sendCardRequests` call, so that a navigation cannot stop the undo part-way.
            deleteAnnotation: (annotationId, annotationType, options) =>
                deleteAnnotation(annotationId, annotationType, undefined, {
                    ...options,
                    skipRefetch: true
                }),
            createAnnotation: (input, options) =>
                createAnnotation(input, { ...options, skipRefetch: true }),
            refetch: () => {
                refetch();
                refetchSample();
            },
            description:
                created.length === 1 ? 'Create annotation' : `Create ${created.length} annotations`
        });
    };

    const saveAnnotationPreviews = async <P extends SavablePreview>(
        params: SaveAnnotationPreviewsParams<P>
    ) => {
        const historyGeneration = getHistoryGeneration();
        // Edits can continue while the save runs. They are newer than the save.
        const undoStackBefore = get(reversibleActions);
        const labelIds = await getLabelIds(params.previews.map(({ className }) => className));
        const created: CreatedAnnotation[] = [];
        // Sequential, because one mutation only resolves the callbacks of its last call.
        try {
            for (const { preview, className } of params.previews) {
                const input: AnnotationCreateInput = {
                    parent_sample_id: params.sampleId,
                    annotation_label_id: labelIds.get(className)!,
                    annotation_collection_name: params.annotationSource || undefined,
                    ...previewToCreateInput({ preview, saveAs: params.saveAs })
                };
                const { sample_id, annotation_type } = await createAnnotation(input, {
                    skipRefetch: true
                });
                created.push({ annotationId: sample_id, annotationType: annotation_type, input });
                params.onPreviewSaved(preview);
            }
        } finally {
            // Also after a failure, so the annotations that were saved can be undone. A clear,
            // e.g. on navigation, means that the history belongs to another view.
            if (getHistoryGeneration() === historyGeneration)
                addSaveToUndoStack(created, undoStackBefore);
            refetch();
        }
    };

    return { saveAnnotationPreviews };
};
