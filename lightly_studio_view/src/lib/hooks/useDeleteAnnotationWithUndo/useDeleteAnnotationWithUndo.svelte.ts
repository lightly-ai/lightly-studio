import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { useMaskEditStore } from '$lib/contexts/maskEditStore';
import { useAnnotationCollections } from '$lib/hooks/useAnnotationCollections/useAnnotationCollections';
import { useAnnotationLabels } from '$lib/hooks/useAnnotationLabels/useAnnotationLabels';
import { useCreateAnnotation } from '$lib/hooks/useCreateAnnotation/useCreateAnnotation';
import { useDeleteAnnotation } from '$lib/hooks/useDeleteAnnotation/useDeleteAnnotation';
import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
import { addAnnotationDeleteToUndoStack } from '$lib/services/addAnnotationDeleteToUndoStack';
import { annotationIds } from '$lib/services/annotationIdMap';
import { sendCardRequest } from '$lib/services/maskEditStore';

/**
 * Returns the action that deletes an annotation and, once the delete succeeded, adds the undo
 * that re-creates it in its class and source. A second call for an annotation whose delete runs
 * is ignored, so a double click deletes once and adds one undo entry. Nothing is deleted while
 * the classes or sources load, as the undo needs both. The delete, its undo and its redo go
 * through the mask edit store of the sample shown when the delete starts. Call it during
 * component init.
 */
export const useDeleteAnnotationWithUndo = (getCollectionId: () => string) => {
    const labels = useAnnotationLabels(() => ({ collectionId: getCollectionId() }));
    const sources = useAnnotationCollections(() => ({ collectionId: getCollectionId() }));
    const { createAnnotation } = useCreateAnnotation({ getCollectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId });
    const { addReversibleAction } = useGlobalStorage();
    const maskEditStore = useMaskEditStore();

    // The annotations whose delete runs.
    const deletingIds = new Set<string>();
    /** Resolves to whether the annotation was deleted. */
    const deleteWithUndo = async (
        annotation: AnnotationView,
        refetch: () => unknown
    ): Promise<boolean> => {
        if (!labels.data || !sources.data || deletingIds.has(annotation.sample_id)) return false;
        // Read before the request: undo re-creates the annotation as it was.
        const undoLabels = labels.data;
        const undoSources = sources.data;
        const store = maskEditStore && get(maskEditStore);
        const collectionId = getCollectionId();
        const { sample_id: annotationId, annotation_type: annotationType } = annotation;
        deletingIds.add(annotationId);
        try {
            await sendCardRequest(store, {
                send: () =>
                    deleteAnnotation(
                        annotationIds.resolve(annotationId),
                        annotationType,
                        collectionId
                    ),
                deletes: annotationId
            });
        } catch {
            toast.error('Failed to delete annotation. Please try again.');
            return false;
        } finally {
            deletingIds.delete(annotationId);
        }
        addAnnotationDeleteToUndoStack({
            annotation,
            labels: undoLabels,
            sources: undoSources,
            addReversibleAction,
            createAnnotation: (input, options) =>
                sendCardRequest(store, {
                    send: () => createAnnotation(input, { ...options, collectionId })
                }),
            deleteAnnotation: (id, type, options) =>
                sendCardRequest(store, {
                    send: () =>
                        deleteAnnotation(annotationIds.resolve(id), type, collectionId, options),
                    deletes: id
                }),
            refetch
        });
        toast.success('Annotation deleted successfully');
        refetch();
        return true;
    };

    return { deleteWithUndo };
};
