import type { AnnotationCreateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { useAnnotationLabels, useCreateAnnotation, useDeleteAnnotation } from '#lib/hooks/index.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { addAnnotationCreateToUndoStack } from '#lib/services/addAnnotationCreateToUndoStack.ts';
import { buildAnnotationShapeInput } from '#lib/services/buildAnnotationShapeInput.ts';
import { get, writable } from 'svelte/store';
import { toast } from 'svelte-sonner';

interface Params {
    collectionId: string;
    annotation: AnnotationView;
    onCopied: () => void;
}

export const useCopyAnnotationToSource = (getParams: () => Params) => {
    const labels = useAnnotationLabels(() => ({ collectionId: getParams().collectionId }));
    const getCollectionId = () => getParams().collectionId;
    const { createAnnotation } = useCreateAnnotation({ getCollectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId });
    const { addReversibleAction } = useGlobalStorage();
    const pending = writable(false);
    const copy = async (sourceName: string) => {
        if (get(pending)) return false;
        const { annotation, onCopied, collectionId } = getParams();
        const labelName = annotation.annotation_label.annotation_label_name;
        const label = labels.data?.find((label) => label.annotation_label_name === labelName);
        if (!label?.annotation_label_id) {
            toast.error('Annotation classes are still loading. Please try again.');
            return false;
        }
        pending.set(true);
        try {
            const input: AnnotationCreateInput = {
                annotation_label_id: label.annotation_label_id,
                annotation_type: annotation.annotation_type,
                annotation_collection_name: sourceName,
                parent_sample_id: annotation.parent_sample_id,
                ...buildAnnotationShapeInput(annotation)
            };
            const created = await createAnnotation(input);
            addAnnotationCreateToUndoStack({
                annotation: created,
                addReversibleAction,
                deleteAnnotation: (id, type, options) =>
                    deleteAnnotation(id, type, collectionId, options),
                refetch: onCopied,
                redoWith: { createAnnotation, input },
                description: 'Duplicate annotation to another annotation source'
            });
            onCopied();
            return true;
        } catch {
            toast.error('Could not duplicate the annotation. Please try again.');
            return false;
        } finally {
            pending.set(false);
        }
    };
    return { copy, pending };
};
