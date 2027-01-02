import { get } from 'svelte/store';
import type { AnnotationCreateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { useMaskEditStore } from '#lib/contexts/maskEditStore.ts';
import {
    useAnnotationCollections,
    useAnnotationLabels,
    useCreateAnnotation,
    useDeleteAnnotation,
    useGlobalStorage
} from '#lib/hooks/index.ts';
import { addAnnotationMoveToUndoStack } from '#lib/services/addAnnotationMoveToUndoStack.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import { buildAnnotationRestoreInput, buildAttributeValuesInput } from '#lib/services/index.ts';
import { buildAnnotationShapeInput } from '#lib/services/buildAnnotationShapeInput.ts';
import {
    createCardDelete,
    sendCardRequest,
    sendCardRequests,
    type MaskEditStore
} from '#lib/services/maskEditStore/index.ts';
import { toast } from 'svelte-sonner';

/**
 * Moves an annotation to another annotation source by copying it there and deleting the
 * original, with undo. The copy keeps the class, type, parent sample, geometry and attribute
 * values, but not the confidence. When the delete fails, the copy stays and the original is
 * reported as still there. The move takes the attribute values of the original out of its object
 * track, so later frames that inherited them show the values from an earlier frame.
 * A move that starts while another runs does nothing. The move, its undo and its redo go through
 * the mask edit store of the sample shown when the move starts.
 */
export const useMoveAnnotationByCopy = (getCollectionId: () => string) => {
    const labels = useAnnotationLabels(() => ({ collectionId: getCollectionId() }));
    const sources = useAnnotationCollections(() => ({ collectionId: getCollectionId() }));
    const { createAnnotation } = useCreateAnnotation({ getCollectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId });
    const { addReversibleAction } = useGlobalStorage();
    const maskEditStore = useMaskEditStore();
    let isMoving = $state(false);

    /** The ID of the copy, or null when nothing was copied. */
    const moveByCopy = async (
        annotation: AnnotationView,
        sourceName: string,
        refetch: () => void
    ): Promise<string | null> => {
        if (isMoving) return null;
        const labelName = annotation.annotation_label.annotation_label_name;
        const label = labels.data?.find((label) => label.annotation_label_name === labelName);
        // Undo re-creates the original in its source, so the move waits for the source names.
        const isOriginalSourceLoaded = sources.data?.some(
            (source) => source.collection_id === annotation.annotation_collection_id
        );
        if (!label?.annotation_label_id || !sources.data || !isOriginalSourceLoaded) {
            toast.error('Annotation classes and sources are still loading. Please try again.');
            return null;
        }
        const copyInput: AnnotationCreateInput = {
            annotation_label_id: label.annotation_label_id,
            annotation_type: annotation.annotation_type,
            annotation_collection_name: sourceName,
            parent_sample_id: annotation.parent_sample_id,
            ...buildAnnotationShapeInput(annotation),
            // The copy has no object track, so it also stores the values from an earlier frame.
            attribute_values: buildAttributeValuesInput(annotation.attribute_values)
        };
        isMoving = true;
        try {
            return await copyThenDelete({
                annotation,
                copyInput,
                originalInput: buildAnnotationRestoreInput(
                    annotation,
                    label.annotation_label_id,
                    sources.data
                ),
                refetch
            });
        } finally {
            isMoving = false;
        }
    };

    const copyThenDelete = async ({
        annotation,
        copyInput,
        originalInput,
        refetch
    }: {
        annotation: AnnotationView;
        copyInput: AnnotationCreateInput;
        originalInput: AnnotationCreateInput;
        refetch: () => void;
    }): Promise<string | null> => {
        const store = maskEditStore && get(maskEditStore);
        const collectionId = getCollectionId();
        const [copied, originalDeleted] = sendCopyAndDelete({
            store,
            collectionId,
            annotation,
            copyInput
        });
        // The delete rejects too when the copy fails. Its handler is attached before the copy is
        // awaited, so that rejection is never unhandled.
        const originalDeletion = originalDeleted.then(
            () => true,
            () => false
        );
        let copy: { sample_id: string; annotation_type: string };
        try {
            copy = await copied;
        } catch {
            toast.error('Could not move the annotation. Please try again.');
            return null;
        }
        const isOriginalDeleted = await originalDeletion;
        if (!isOriginalDeleted) {
            toast.error(
                `Copied to ${copyInput.annotation_collection_name}, but the original is still there.`
            );
        }
        addAnnotationMoveToUndoStack({
            copy,
            original: isOriginalDeleted ? originalInput : null,
            copyInput,
            originalId: annotation.sample_id,
            addReversibleAction,
            createAnnotation: (input, options) =>
                sendCardRequest(store, {
                    send: () => createAnnotation(input, { ...options, collectionId })
                }),
            deleteAnnotation: createCardDelete({ store, collectionId, deleteAnnotation }),
            refetch
        });
        return copy.sample_id;
    };

    /** Queues both in one step, so a navigation can't come between them. */
    const sendCopyAndDelete = ({
        store,
        collectionId,
        annotation,
        copyInput
    }: SendCopyAndDeleteParams) =>
        sendCardRequests(store, [
            { send: () => createAnnotation(copyInput, { collectionId }) },
            {
                send: () =>
                    deleteAnnotation(
                        annotationIds.resolve(annotation.sample_id),
                        annotation.annotation_type,
                        collectionId
                    ),
                deletes: annotation.sample_id
            }
        ]);

    return {
        moveByCopy,
        get isMoving() {
            return isMoving;
        }
    };
};

interface SendCopyAndDeleteParams {
    store: MaskEditStore | undefined;
    collectionId: string;
    annotation: Pick<AnnotationView, 'sample_id' | 'annotation_type'>;
    copyInput: AnnotationCreateInput;
}
