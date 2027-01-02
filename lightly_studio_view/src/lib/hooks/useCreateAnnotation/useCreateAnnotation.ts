import {
    type AnnotationCreateInput,
    type CreateAnnotationResponse
} from '#lib/api/lightly_studio_local/index.ts';
import { createAnnotationMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createMutation } from '@tanstack/svelte-query';
import { usePostHog } from '#lib/hooks/index.ts';
import { useInvalidateAnnotationQueries } from '#lib/hooks/useInvalidateAnnotationQueries/index.ts';
import { useReversibleActions, type EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';
import { page } from '$app/state';

interface CreateAnnotationOptions extends EditRequestOptions {
    skipRefetch?: boolean;
    /** Tool that created the annotation, sent with the analytics event. */
    tool?: string;
    /** The collection to create in. Defaults to `getCollectionId()`. */
    collectionId?: string;
}

export const useCreateAnnotation = ({ getCollectionId }: { getCollectionId: () => string }) => {
    const mutation = createMutation(() => createAnnotationMutation());
    const { trackEvent } = usePostHog();
    const refetch = useInvalidateAnnotationQueries();
    const { invalidateRedo } = useReversibleActions();

    // Pass `skipRefetch` to create many annotations and call `refetch` once at the end.
    const createAnnotation = async (
        inputs: AnnotationCreateInput,
        {
            skipRefetch = false,
            fromHistory = false,
            tool,
            collectionId = getCollectionId()
        }: CreateAnnotationOptions = {}
    ): Promise<CreateAnnotationResponse> => {
        // No per-call callbacks: TanStack drops them when the observer unmounts.
        const data = await mutation.mutateAsync({
            path: {
                collection_id: collectionId
            },
            body: inputs
        });
        if (!fromHistory) invalidateRedo();
        if (!skipRefetch) refetch(collectionId);
        trackEvent('annotation_created', {
            collection_id: collectionId,
            annotation_type: data.annotation_type,
            parent_sample_type: page.params.collection_type,
            label_name: data.annotation_label.annotation_label_name,
            ...(tool && { tool })
        });
        return data;
    };

    return {
        createAnnotation,
        refetch: () => refetch(getCollectionId())
    };
};
