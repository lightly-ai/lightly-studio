import { render, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { useEvaluationRunsMetrics } from './useEvaluationRunsMetrics';

const { getEvaluationRunsMetrics } = vi.hoisted(() => ({ getEvaluationRunsMetrics: vi.fn() }));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getEvaluationRunsMetrics
}));

const metrics = [{ evaluation_run_id: 'run-1' }, { evaluation_run_id: 'run-2' }];

const renderHook = (params: { enabled?: boolean } = {}) => {
    let query!: ReturnType<typeof useEvaluationRunsMetrics>;
    render(QueryHarness, {
        props: {
            setup: () => {
                query = useEvaluationRunsMetrics(() => ({
                    datasetId: 'dataset-1',
                    runIds: ['run-1', 'run-2'],
                    ...params
                }));
            }
        }
    });
    return query;
};

describe('useEvaluationRunsMetrics', () => {
    beforeEach(() => {
        getEvaluationRunsMetrics.mockReset().mockResolvedValue({ data: metrics });
    });

    it('returns the metrics of the given runs', async () => {
        const query = renderHook();

        await waitFor(() => expect(query.data).toEqual(metrics));
        expect(getEvaluationRunsMetrics).toHaveBeenCalledWith(
            expect.objectContaining({
                path: { dataset_id: 'dataset-1' },
                query: { run_ids: ['run-1', 'run-2'] }
            })
        );
    });

    it('sends no request when it is disabled', () => {
        const query = renderHook({ enabled: false });

        expect(query.fetchStatus).toBe('idle');
        expect(getEvaluationRunsMetrics).not.toHaveBeenCalled();
    });
});
