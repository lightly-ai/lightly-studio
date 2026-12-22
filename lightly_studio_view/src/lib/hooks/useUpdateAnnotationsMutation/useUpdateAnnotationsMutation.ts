import { type AnnotationUpdateInput } from '#lib/api/lightly_studio_local/index.ts';
import { updateAnnotationsMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createMutation, useQueryClient } from '@tanstack/svelte-query';
import { useImageAnnotationCountsQueryKey } from '#lib/hooks/useImageAnnotationCounts/useImageAnnotationCounts.ts';
import { usePostHog } from '#lib/hooks/index.ts';
import { useInvalidateAnnotationGridQueries } from '#lib/hooks/useInvalidateAnnotationGridQueries/index.ts';
import { useInvalidateEvaluationRunsQueries } from '#lib/hooks/useEvaluationRuns/useEvaluationRuns.ts';
import { useReversibleActions, type EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';

export const useUpdateAnnotationsMutation = ({
    getCollectionId
}: {
    getCollectionId: () => string;
}) => {
    const mutation = createMutation(() => updateAnnotationsMutation());

    const client = useQueryClient();
    const { trackEvent } = usePostHog();
    const invalidateAnnotationGridQueries = useInvalidateAnnotationGridQueries();
    const invalidateEvaluationRunsQueries = useInvalidateEvaluationRunsQueries();
    const { invalidateRedo } = useReversibleActions();

    const refetch = (collectionId: string) => {
        invalidateAnnotationGridQueries(collectionId);
        client.invalidateQueries({
            queryKey: useImageAnnotationCountsQueryKey
        });
        // Annotation mutations can mark evaluation runs as stale, so refresh the runs list.
        invalidateEvaluationRunsQueries();
    };

    const updateAnnotations = async (
        inputs: AnnotationUpdateInput[],
        collectionId: string = getCollectionId(),
        options: EditRequestOptions = {}
    ) => {
        await mutation.mutateAsync({
            path: {
                collection_id: collectionId
            },
            body: inputs
        });
        if (!options.fromHistory) invalidateRedo();
        refetch(collectionId);
        const isLabelUpdate = inputs.length === 1 && inputs[0].label_name != null;
        if (isLabelUpdate) {
            trackEvent('annotation_label_updated', {
                collection_id: collectionId,
                annotation_id: inputs[0].annotation_id,
                label_name: inputs[0].label_name
            });
        } else if (inputs.length > 1) {
            trackEvent('annotations_bulk_labeled', {
                collection_id: collectionId,
                annotation_ids: inputs.map((input) => input.annotation_id),
                annotation_count: inputs.length
            });
        }
    };

    return {
        updateAnnotations
    };
};
