import { createMutation, useQueryClient } from '@tanstack/svelte-query';
import {
    deleteRunMutation,
    getEvaluationRunsQueryKey,
    getEvaluationSampleMetricsInfoQueryKey
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
import { useAnnotationSortBy } from '#lib/hooks/useAnnotationSortBy/useAnnotationSortBy.ts';
import { ANNOTATIONS_INFINITE_QUERY_KEY_ROOT } from '#lib/hooks/useAnnotationsInfinite/index.ts';
import type { ImageSortExpr } from '#lib/hooks/index.ts';
import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';

interface Params {
    datasetId: string;
    run: { id: string; name: string };
    onSuccess: () => void;
}

export const useDeleteEvaluationRun = (getParams: () => Params) => {
    const client = useQueryClient();
    const filters = useImageFilters();
    const { clearRun } = useAnnotationSortBy();

    const removeRunSort = (runName: string) => {
        const sort = get(filters.imageSortBy);
        const remaining = sort?.filter((expr) => !isRunMetricSort(expr, runName));
        if (remaining?.length === sort?.length) return;
        filters.updateSortBy(remaining?.length ? remaining : null);
    };

    const removeRunConfusionCell = (runId: string) => {
        const cell = get(filters.imageFilter)?.sample_filter?.confusion_cell;
        if (cell?.evaluation_run_id === runId) {
            filters.updateConfusionCell(null);
        }
    };

    const invalidateRunQueries = (datasetId: string) => {
        for (const queryKey of getRunQueryKeys(datasetId)) {
            client.invalidateQueries({ queryKey });
        }
    };

    const mutation = createMutation(() => ({
        ...deleteRunMutation(),
        onSuccess: () => {
            const { datasetId, run, onSuccess } = getParams();
            removeRunSort(run.name);
            removeRunConfusionCell(run.id);
            clearRun(run.id);
            invalidateRunQueries(datasetId);
            toast.success('Evaluation deleted');
            onSuccess();
        },
        onError: () => toast.error('Failed to delete evaluation. Try again.')
    }));
    const remove = () => {
        if (mutation.isPending) return;
        const { datasetId, run } = getParams();
        mutation.mutate({ path: { dataset_id: datasetId, run_id: run.id } });
    };
    return { mutation, remove };
};

const isRunMetricSort = (expr: ImageSortExpr, runName: string): boolean =>
    expr.source === 'evaluation_metric' && expr.evaluation_run_name === runName;

const getRunQueryKeys = (datasetId: string) => {
    const path = { dataset_id: datasetId };
    // Annotation metrics are cached by source rather than dataset.
    return [
        getEvaluationRunsQueryKey({ path }),
        getEvaluationSampleMetricsInfoQueryKey({ path }),
        [{ _id: 'getEvaluationAnnotationMetricsInfo' }],
        ['readImagesInfinite'],
        [ANNOTATIONS_INFINITE_QUERY_KEY_ROOT]
    ];
};
