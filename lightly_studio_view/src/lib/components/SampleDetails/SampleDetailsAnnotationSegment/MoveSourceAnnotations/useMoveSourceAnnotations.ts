import { useGlobalStorage, useMoveAnnotationsToSource, usePostHog } from '$lib/hooks';
import { addAnnotationsMoveToUndoStack } from '$lib/services/addAnnotationsMoveToUndoStack';
import { toast } from 'svelte-sonner';
import { get, readonly, writable } from 'svelte/store';
import { createSampleTag, type SampleTag } from './sampleTag';

interface UseMoveSourceAnnotationsParams {
    collectionId: string;
    sampleId: string;
    /** The tags that the sample has now. */
    sampleTagIds: string[];
    refetch: () => void;
}

interface MoveAllParams {
    annotationIds: string[];
    fromSourceId: string;
    toSource: { id: string; name: string };
    /** The tag to add the sample to after the move, or null for no tag. */
    tag: { id: string; name: string } | null;
}

/**
 * Moves annotations of a sample to a different annotation source, and adds the sample to a tag.
 * One undo reverts both. A move that starts while another runs does nothing.
 */
export const useMoveSourceAnnotations = (getParams: () => UseMoveSourceAnnotationsParams) => {
    const { moveAnnotationsToSource } = useMoveAnnotationsToSource({
        getCollectionId: () => getParams().collectionId
    });
    const { addReversibleAction } = useGlobalStorage();
    const { trackEvent } = usePostHog();
    const isMoving = writable(false);

    /** Returns whether the annotations were moved. */
    const moveAll = async (move: MoveAllParams): Promise<boolean> => {
        if (get(isMoving)) return false;
        isMoving.set(true);
        try {
            return await moveAndTag(move);
        } finally {
            isMoving.set(false);
        }
    };

    const moveAndTag = async ({
        annotationIds,
        fromSourceId,
        toSource,
        tag
    }: MoveAllParams): Promise<boolean> => {
        const { collectionId, refetch } = getParams();
        let copyIds: string[];
        try {
            copyIds = await moveAnnotationsToSource(annotationIds, toSource.id);
        } catch {
            toast.error('Failed to move the annotations. Please try again.');
            return false;
        }
        const addedTag = tag === null ? null : await addSampleToTag(tag);
        addAnnotationsMoveToUndoStack({
            originalIds: annotationIds,
            copyIds,
            originalSourceId: fromSourceId,
            targetSourceId: toSource.id,
            addedTag,
            addReversibleAction,
            moveAnnotationsToSource,
            refetch
        });
        trackEvent('annotations_moved', {
            collection_id: collectionId,
            annotation_count: annotationIds.length,
            added_to_tag: addedTag !== null
        });
        refetch();
        const tagMessage = addedTag === null ? '' : ` and added the image to tag "${tag?.name}"`;
        toast.success(
            `Moved ${annotationIds.length} annotations to "${toSource.name}"${tagMessage}`
        );
        return true;
    };

    /** Returns the added tag, or null when the sample has the tag already or the add fails. */
    const addSampleToTag = async (tag: { id: string; name: string }): Promise<SampleTag | null> => {
        const { collectionId, sampleId, sampleTagIds } = getParams();
        if (sampleTagIds.includes(tag.id)) return null;
        const sampleTag = createSampleTag({ collectionId, sampleId, tagId: tag.id });
        try {
            await sampleTag.add();
        } catch {
            toast.error(`Moved the annotations, but failed to add the image to tag "${tag.name}".`);
            return null;
        }
        return sampleTag;
    };

    return { moveAll, isMoving: readonly(isMoving) };
};
