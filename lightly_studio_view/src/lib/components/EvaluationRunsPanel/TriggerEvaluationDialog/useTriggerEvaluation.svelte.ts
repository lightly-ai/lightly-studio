import {
    createEvaluationRunMutation,
    getEvaluationRunsQueryKey,
    getEvaluationSampleMetricsInfoQueryKey
} from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import type { CreateEvaluationRunData } from '$lib/api/lightly_studio_local/types.gen';
import { createMutation, useQueryClient } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { usePostHog } from '$lib/hooks';
import { getErrorMessage } from '$lib/api/ApiError';
import { isMatchingRequest } from './TriggerEvaluationDialog.helpers';

type EvaluationRunRequest = CreateEvaluationRunData['body'];

interface UseTriggerEvaluationParams {
    datasetId: string;
}

/**
 * Mutation hook to trigger a new evaluation run.
 *
 * On success it shows a toast and invalidates the dataset's evaluation runs
 * query so the new run appears in the panel.
 */
export const useTriggerEvaluation = (getParams: () => UseTriggerEvaluationParams) => {
    const mutation = createMutation(() => createEvaluationRunMutation());
    const client = useQueryClient();
    const { trackEvent } = usePostHog();

    const trigger = (body: EvaluationRunRequest): Promise<boolean> => {
        return new Promise((resolve) => {
            const { datasetId } = getParams();
            mutation.mutate(
                { path: { dataset_id: datasetId }, body },
                {
                    onSuccess: () => {
                        const matchingConfig = isMatchingRequest(body) ? body.config : undefined;
                        trackEvent('evaluation_run_started', {
                            collection_id: body.collection_id,
                            evaluation_type: body.task_type,
                            iou_threshold: matchingConfig?.iou_threshold ?? null,
                            class_wise: matchingConfig?.classwise ?? null,
                            has_tag_filter: !!body.filter
                        });
                        toast.success('Evaluation started');
                        const path = { dataset_id: datasetId };
                        // Refresh the runs list and the per-run metric bounds that
                        // feed the sort options, so both update without a reload.
                        client.invalidateQueries({
                            queryKey: getEvaluationRunsQueryKey({ path })
                        });
                        client.invalidateQueries({
                            queryKey: getEvaluationSampleMetricsInfoQueryKey({ path })
                        });
                        resolve(true);
                    },
                    onError: (error) => {
                        toast.error(getErrorMessage(error, 'Failed to start evaluation'));
                        resolve(false);
                    }
                }
            );
        });
    };

    return { mutation, trigger };
};
