import type { AnnotationCreateInput, AnnotationView } from '$lib/api/lightly_studio_local';
import { useMaskEditStore } from '$lib/contexts/maskEditStore';
import { useAnnotationLabels, useCreateAnnotation, useDeleteAnnotation } from '$lib/hooks';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import {
    addAnnotationCreateToUndoStack,
    ANNOTATION_DUPLICATE_GROUP_ID
} from '$lib/services/addAnnotationCreateToUndoStack';
import { annotationIds } from '$lib/services/annotationIdMap';
import { buildAnnotationShapeInput } from '$lib/services/buildAnnotationShapeInput';
import { sendCardRequest } from '$lib/services/maskEditStore';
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
 * conflict with the requests in the store's queue. Call it during component init.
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
                ...buildAnnotationShapeInput(annotation)
            };
            const created = await createAnnotation(input);
            addAnnotationCreateToUndoStack({
                annotation: created,
                addReversibleAction,
                deleteAnnotation: (id, type, options) =>
                    sendCardRequest(store, {
                        send: () =>
                            deleteAnnotation(
                                annotationIds.resolve(id),
                                type,
                                collectionId,
                                options
                            ),
                        deletes: id
                    }),
                refetch: onCopied,
                redoWith: { createAnnotation, input },
                description: 'Duplicate annotation to another annotation source',
                groupId: ANNOTATION_DUPLICATE_GROUP_ID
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
