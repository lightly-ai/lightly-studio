import type {
    AnnotationCreateInput,
    CreateAnnotationResponse
} from '$lib/api/lightly_studio_local';
import { useCreateAnnotation, useDeleteAnnotation, useGlobalStorage } from '$lib/hooks';
import { addAnnotationsCreateToUndoStack } from '$lib/services';
import { useLabelIds } from './useLabelIds';
import { previewToCreateInput } from './useSaveAnnotationPreviews.helpers';

type SavablePreview = Parameters<typeof previewToCreateInput>[0]['preview'];

interface SaveAnnotationPreviewsParams<P extends SavablePreview> {
    sampleId: string;
    saveAs: Parameters<typeof previewToCreateInput>[0]['saveAs'];
    annotationSource: string | null | undefined;
    previews: { preview: P; className: string }[];
    onPreviewSaved: (preview: P) => void;
}

// Saves accepted previews and reports each saved one, so a retry after a failure only has to
// submit the previews that are left.
export const useSaveAnnotationPreviews = ({
    getCollectionId,
    getDatasetId
}: {
    getCollectionId: () => string;
    getDatasetId: () => string;
}) => {
    const { createAnnotation, refetch } = useCreateAnnotation({ getCollectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId });
    const { addReversibleAction } = useGlobalStorage();
    const { getLabelIds } = useLabelIds({ getCollectionId, getDatasetId });

    const addSaveToUndoStack = (
        created: { annotation: CreateAnnotationResponse; input: AnnotationCreateInput }[]
    ) => {
        if (created.length === 0) return;
        addAnnotationsCreateToUndoStack({
            created,
            addReversibleAction,
            deleteAnnotation: (annotationId, annotationType, options) =>
                deleteAnnotation(annotationId, annotationType, undefined, options),
            createAnnotation,
            refetch,
            description:
                created.length === 1 ? 'Create annotation' : `Create ${created.length} annotations`
        });
    };

    const saveAnnotationPreviews = async <P extends SavablePreview>(
        params: SaveAnnotationPreviewsParams<P>
    ) => {
        const labelIds = await getLabelIds(params.previews.map(({ className }) => className));
        const created: Parameters<typeof addSaveToUndoStack>[0] = [];
        // Sequential, because one mutation only resolves the callbacks of its last call.
        try {
            for (const { preview, className } of params.previews) {
                const input: AnnotationCreateInput = {
                    parent_sample_id: params.sampleId,
                    annotation_label_id: labelIds.get(className)!,
                    annotation_collection_name: params.annotationSource || undefined,
                    ...previewToCreateInput({ preview, saveAs: params.saveAs })
                };
                const annotation = await createAnnotation(input, { skipRefetch: true });
                created.push({ annotation, input });
                params.onPreviewSaved(preview);
            }
        } finally {
            // Also after a failure, so the annotations that were saved can be undone.
            addSaveToUndoStack(created);
            refetch();
        }
    };

    return { saveAnnotationPreviews };
};
