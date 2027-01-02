import { beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { useImageFilters } from '#lib/hooks/index.ts';
import { ANNOTATIONS_INFINITE_QUERY_KEY_ROOT } from '#lib/hooks/useAnnotationsInfinite/index.ts';
import { useDeleteEvaluationRun } from './useDeleteEvaluationRun.svelte';

const mocks = vi.hoisted(() => ({
    invalidateQueries: vi.fn(),
    onSuccess: undefined as undefined | (() => void)
}));
vi.mock('@tanstack/svelte-query', async (original) => ({
    ...(await original<typeof import('@tanstack/svelte-query')>()),
    useQueryClient: () => ({ invalidateQueries: mocks.invalidateQueries }),
    createMutation: (options: () => { onSuccess: () => void }) => {
        mocks.onSuccess = options().onSuccess;
        return { isPending: false, mutate: vi.fn() };
    }
}));
vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const run = { id: 'run-1', name: 'run-1' };

const metricSort = (runName: string) => ({
    source: 'evaluation_metric' as const,
    evaluation_run_name: runName,
    metric_name: 'fp',
    direction: 'desc' as const
});

const deleteRun = (onSuccess = vi.fn()) => {
    useDeleteEvaluationRun(() => ({ datasetId: 'dataset-1', run, onSuccess }));
    mocks.onSuccess?.();
};

describe('useDeleteEvaluationRun', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('keeps the sort expressions of other runs', () => {
        const filters = useImageFilters();
        filters.updateSortBy([metricSort('run-1'), metricSort('other-run')]);

        deleteRun();

        expect(get(filters.imageSortBy)).toEqual([metricSort('other-run')]);
    });

    it('keeps an empty sort when no sort is set', () => {
        const filters = useImageFilters();
        filters.updateSortBy(null);

        deleteRun();

        expect(get(filters.imageSortBy)).toBeNull();
    });

    it('refreshes the evaluation queries and reports success', () => {
        const onSuccess = vi.fn();

        deleteRun(onSuccess);

        const queryKeys = mocks.invalidateQueries.mock.calls.map(([{ queryKey }]) => queryKey);
        expect(queryKeys).toEqual([
            [expect.objectContaining({ _id: 'getEvaluationRuns' })],
            [expect.objectContaining({ _id: 'getEvaluationSampleMetricsInfo' })],
            [{ _id: 'getEvaluationAnnotationMetricsInfo' }],
            ['readImagesInfinite'],
            [ANNOTATIONS_INFINITE_QUERY_KEY_ROOT]
        ]);
        expect(toast.success).toHaveBeenCalledWith('Evaluation deleted');
        expect(onSuccess).toHaveBeenCalledOnce();
    });
});
