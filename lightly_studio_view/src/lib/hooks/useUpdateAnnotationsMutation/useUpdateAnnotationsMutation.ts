import { type AnnotationUpdateInput } from '$lib/api/lightly_studio_local';
import { updateAnnotationsMutation } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { createMutation, useQueryClient } from '@tanstack/svelte-query';
import { useImageAnnotationCountsQueryKey } from '$lib/hooks/useImageAnnotationCounts/useImageAnnotationCounts';
import { usePostHog } from '$lib/hooks';
import { useInvalidateAnnotationGridQueries } from '$lib/hooks/useInvalidateAnnotationGridQueries';
import { useInvalidateEvaluationRunsQueries } from '$lib/hooks/useEvaluationRuns/useEvaluationRuns';
import { useReversibleActions, type EditRequestOptions } from '$lib/hooks/useReversibleActions';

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
        const labelInputs = inputs.filter((input) => input.label_name != null);
        if (inputs.length === 1) {
            trackEvent('annotation_label_updated', {
                collection_id: collectionId,
                annotation_id: inputs[0].annotation_id,
                label_name: labelInputs[0]?.label_name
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
