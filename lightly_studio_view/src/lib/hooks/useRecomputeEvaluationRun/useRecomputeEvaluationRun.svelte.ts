import {
    getEvaluationRunMetricsQueryKey,
    getEvaluationRunsQueryKey,
    getEvaluationSampleMetricsInfoQueryKey,
    recomputeEvaluationRunMutation
} from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { recomputeEvaluationRun, updateRun } from '$lib/api/lightly_studio_local';
import { createMutation, useQueryClient } from '@tanstack/svelte-query';
import { ANNOTATIONS_INFINITE_QUERY_KEY_ROOT } from '$lib/hooks/useAnnotationsInfinite';
import { toast } from 'svelte-sonner';
import { getErrorMessage } from '$lib/api/ApiError';

interface UseRecomputeEvaluationRunParams {
    /** The dataset the evaluation run belongs to. */
    datasetId: string;
    /** The evaluation run to recompute. */
    runId: string;
    config?: Record<string, unknown>;
    onSuccess?: () => void;
}

export const useRecomputeEvaluationRun = (getParams: () => UseRecomputeEvaluationRunParams) => {
    const mutation = createMutation(() => ({
        ...recomputeEvaluationRunMutation(),
        mutationFn: async (variables) => {
            const { config } = getParams();
            const { data } =
                config === undefined
                    ? await recomputeEvaluationRun({ ...variables, throwOnError: true })
                    : await updateRun({ ...variables, body: { config }, throwOnError: true });
            return data;
        }
    }));
    const client = useQueryClient();

    const recompute = () => {
        const { datasetId, runId, onSuccess } = getParams();
        mutation.mutate(
            { path: { dataset_id: datasetId, run_id: runId } },
            {
                onSuccess: () => {
                    toast.success('Evaluation recomputed');
                    onSuccess?.();
                    const path = { dataset_id: datasetId };
                    client.invalidateQueries({
                        queryKey: getEvaluationRunsQueryKey({ path })
                    });
                    client.invalidateQueries({
                        queryKey: getEvaluationSampleMetricsInfoQueryKey({ path })
                    });
                    client.invalidateQueries({
                        queryKey: ['getEvaluationConfusionMatrix', datasetId, runId]
                    });
                    client.invalidateQueries({
                        queryKey: getEvaluationRunMetricsQueryKey({
                            path: { dataset_id: datasetId, evaluation_run_id: runId }
                        })
                    });
                    // Recomputing changes the per-annotation metrics the grid sorts by, so every
                    // cached annotation list is stale, whichever annotation source it belongs to.
                    client.invalidateQueries({
                        queryKey: [ANNOTATIONS_INFINITE_QUERY_KEY_ROOT]
                    });
                },
                onError: (error) => {
                    toast.error(getErrorMessage(error, 'Failed to recompute evaluation'));
                }
            }
        );
    };

    return { mutation, recompute };
};
