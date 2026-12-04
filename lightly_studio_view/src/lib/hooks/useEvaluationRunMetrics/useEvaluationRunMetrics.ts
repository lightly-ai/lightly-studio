import { getEvaluationRunMetricsOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { createQuery } from '@tanstack/svelte-query';

interface Params {
    datasetId: string;
    evaluationRunId: string;
    /** Set to false to skip fetching, for example for a run without average precision. */
    enabled?: boolean;
}

/** Fetches the aggregate metrics of an evaluation run, including the mAP. */
export const useEvaluationRunMetrics = (getParams: () => Params) =>
    createQuery(() => {
        const { datasetId, evaluationRunId, enabled = true } = getParams();
        return {
            ...getEvaluationRunMetricsOptions({
                path: { dataset_id: datasetId, evaluation_run_id: evaluationRunId }
            }),
            enabled
        };
    });
