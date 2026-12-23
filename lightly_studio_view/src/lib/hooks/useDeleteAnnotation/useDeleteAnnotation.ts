import { deleteAnnotationMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createMutation } from '@tanstack/svelte-query';
import { usePostHog } from '#lib/hooks/index.ts';
import { useInvalidateAnnotationQueries } from '#lib/hooks/useInvalidateAnnotationQueries/index.ts';
import { useReversibleActions, type EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';

interface DeleteAnnotationOptions extends EditRequestOptions {
    /** What started the delete. Left out for deletes that no single action starts. */
    trigger?: 'keyboard' | 'button';
    /** Skips the refresh, so a caller that deletes many annotations refreshes once at the end. */
    skipRefetch?: boolean;
}

export const useDeleteAnnotation = ({ getCollectionId }: { getCollectionId: () => string }) => {
    const mutation = createMutation(() => deleteAnnotationMutation());
    const { trackEvent } = usePostHog();
    const refetch = useInvalidateAnnotationQueries();
    const { invalidateRedo } = useReversibleActions();

    const deleteAnnotation = async (
        annotationId: string,
        annotationType: string,
        collectionId = getCollectionId(),
        options: DeleteAnnotationOptions = {}
    ): Promise<void> => {
        // No per-call callbacks: TanStack drops them when the observer unmounts.
        await mutation.mutateAsync({
            path: {
                collection_id: collectionId,
                annotation_id: annotationId
            }
        });
        if (!options.fromHistory) invalidateRedo();
        if (!options.skipRefetch) refetch(collectionId);
        trackEvent('annotation_deleted', {
            collection_id: collectionId,
            annotation_type: annotationType,
            ...(options.trigger && { trigger: options.trigger })
        });
    };

    return {
        deleteAnnotation
    };
};
