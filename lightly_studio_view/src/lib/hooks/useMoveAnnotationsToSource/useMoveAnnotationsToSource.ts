import { moveAnnotationsToSourceMutation } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { createMutation } from '@tanstack/svelte-query';
import { useInvalidateAnnotationQueries } from '$lib/hooks/useInvalidateAnnotationQueries';
import { useReversibleActions, type EditRequestOptions } from '$lib/hooks/useReversibleActions';

/**
 * Moves annotations to a different annotation source. The moved annotations get new IDs and
 * have no confidence.
 */
export const useMoveAnnotationsToSource = ({
    getCollectionId
}: {
    getCollectionId: () => string;
}) => {
    const mutation = createMutation(() => moveAnnotationsToSourceMutation());
    const refetch = useInvalidateAnnotationQueries();
    const { invalidateRedo } = useReversibleActions();

    /** Returns the new IDs, in the order of `annotationIds`. */
    const moveAnnotationsToSource = async (
        annotationIds: string[],
        targetSourceId: string,
        options: EditRequestOptions = {}
    ): Promise<string[]> => {
        const collectionId = getCollectionId();
        // No per-call callbacks: TanStack drops them when the observer unmounts.
        const result = await mutation.mutateAsync({
            path: { collection_id: collectionId },
            body: {
                annotation_ids: annotationIds,
                target_annotation_collection_id: targetSourceId
            }
        });
        if (!options.fromHistory) invalidateRedo();
        refetch(collectionId);
        return result.annotation_ids;
    };

    return { moveAnnotationsToSource };
};
