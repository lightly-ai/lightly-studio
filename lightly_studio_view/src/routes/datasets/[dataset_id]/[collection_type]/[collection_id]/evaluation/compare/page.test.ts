import { render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import {
    getEvaluationRuns,
    getEvaluationRunsMetrics
} from '#lib/api/lightly_studio_local/sdk.gen.ts';
import {
    makeMetricsView,
    makeRun
} from '#lib/components/EvaluationComparison/EvaluationComparison.testHelpers.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import ComparePage from './+page.svelte';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getEvaluationRuns: vi.fn(),
    getEvaluationRunsMetrics: vi.fn()
}));

describe('evaluation compare +page.svelte', () => {
    it('compares each run of the link once', async () => {
        page.params = { dataset_id: 'root', collection_type: 'image', collection_id: 'root' };
        page.url = new URL('http://localhost/?runs=run-a,run-b,run-a') as typeof page.url;
        vi.mocked(getEvaluationRuns).mockResolvedValue({
            data: [makeRun({ id: 'run-a' }), makeRun({ id: 'run-b' })]
        } as never);
        vi.mocked(getEvaluationRunsMetrics).mockImplementation((async ({ query }) => ({
            data: query.run_ids.map((runId) => makeMetricsView(runId))
        })) as typeof getEvaluationRunsMetrics);

        render(QueryHarness, {
            component: ComparePage as never,
            childProps: { data: { collection: { dataset_id: 'dataset-1' } } }
        });

        await screen.findByTestId('evaluation-leaderboard');
        expect(getEvaluationRunsMetrics).toHaveBeenCalledWith(
            expect.objectContaining({
                path: { dataset_id: 'dataset-1' },
                query: { run_ids: ['run-a', 'run-b'] }
            })
        );
    });
});
