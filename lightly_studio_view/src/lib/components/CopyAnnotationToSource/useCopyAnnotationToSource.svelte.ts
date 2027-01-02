import type { AnnotationCreateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { useMaskEditStore } from '#lib/contexts/maskEditStore.ts';
import { useAnnotationLabels, useCreateAnnotation, useDeleteAnnotation } from '#lib/hooks/index.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import {
    addAnnotationCreateToUndoStack,
    ANNOTATION_DUPLICATE_GROUP_ID
} from '#lib/services/addAnnotationCreateToUndoStack.ts';
import { buildAnnotationShapeInput } from '#lib/services/buildAnnotationShapeInput.ts';
import { buildAttributeValuesInput } from '#lib/services/index.ts';
import { createCardDelete } from '#lib/services/maskEditStore/index.ts';
import { get, writable } from 'svelte/store';
import { toast } from 'svelte-sonner';

interface Params {
    collectionId: string;
    annotation: AnnotationView;
    onCopied: () => void;
}

/**
 * Returns the action that duplicates an annotation to another annotation source and adds its
 * undo. The undo's delete goes through the mask edit store of the sample shown when the copy
 * starts. The copy's create and the redo's create send directly: a new annotation does not
 * conflict with the requests in the store's queue. A copy that returns after the store is
 * destroyed adds no undo. Call it during component init.
 */
export const useCopyAnnotationToSource = (getParams: () => Params) => {
    const labels = useAnnotationLabels(() => ({ collectionId: getParams().collectionId }));
    const getCollectionId = () => getParams().collectionId;
    const { createAnnotation } = useCreateAnnotation({ getCollectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId });
    const { addReversibleAction } = useGlobalStorage();
    const maskEditStore = useMaskEditStore();
    const pending = writable(false);
    const copy = async (sourceName: string) => {
        if (get(pending)) return false;
        const { annotation, onCopied, collectionId } = getParams();
        const store = maskEditStore && get(maskEditStore);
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
                ...buildAnnotationShapeInput(annotation),
                // The copy has no object track, so it also stores the values from an earlier frame.
                attribute_values: buildAttributeValuesInput(annotation.attribute_values)
            };
            const created = await createAnnotation(input);
            onCopied();
            // A destroyed store refuses the undo's delete, and its undo entries are already cleared.
            if (store?.isDestroyed) return true;
            addAnnotationCreateToUndoStack({
                annotation: created,
                addReversibleAction,
                deleteAnnotation: createCardDelete({ store, collectionId, deleteAnnotation }),
                refetch: onCopied,
                redoWith: { createAnnotation, input },
                description: 'Duplicate annotation to another annotation source',
                groupId: ANNOTATION_DUPLICATE_GROUP_ID
            });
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
