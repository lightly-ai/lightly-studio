import { describe, it, expect, vi, beforeEach } from 'vitest';
import { useEvaluationRuns } from './useEvaluationRuns';
import { getEvaluationRuns } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { getEvaluationRunsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import type { CreateQueryOptions, CreateQueryResult } from '@tanstack/svelte-query';
import type { EvaluationRunView } from '#lib/api/lightly_studio_local/types.gen.ts';
import * as tanstackQuery from '@tanstack/svelte-query';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    getEvaluationRuns: vi.fn()
}));

describe('useEvaluationRuns', () => {
    const mockQueryResult = {
        data: [],
        isSuccess: true,
        subscribe: vi.fn()
    } as unknown as CreateQueryResult<EvaluationRunView[], Error>;

    beforeEach(() => {
        vi.resetAllMocks();
        vi.spyOn(tanstackQuery, 'createQuery').mockReturnValue(mockQueryResult);
    });

    it('creates the query with the correct query key for the given dataset id', () => {
        const datasetId = 'dataset-1';
        const createQuerySpy = vi.spyOn(tanstackQuery, 'createQuery');

        useEvaluationRuns(() => ({ datasetId }));

        const optionsArg = createQuerySpy.mock.calls[0][0]() as CreateQueryOptions;
        const expectedOptions = getEvaluationRunsOptions({
            path: { dataset_id: datasetId }
        });

        expect(optionsArg.queryKey).toEqual(expectedOptions.queryKey);
    });

    it('calls the SDK function with the correct dataset id', async () => {
        const datasetId = 'dataset-2';
        const createQuerySpy = vi.spyOn(tanstackQuery, 'createQuery');

        vi.mocked(getEvaluationRuns).mockResolvedValue(
            [] as unknown as Awaited<ReturnType<typeof getEvaluationRuns>>
        );

        useEvaluationRuns(() => ({ datasetId }));

        const optionsArg = createQuerySpy.mock.calls[0][0]() as CreateQueryOptions;

        await (
            optionsArg.queryFn as (ctx: {
                queryKey: unknown;
                signal: AbortSignal;
            }) => Promise<unknown>
        )({
            queryKey: optionsArg.queryKey,
            signal: new AbortController().signal
        });

        expect(getEvaluationRuns).toHaveBeenCalledWith(
            expect.objectContaining({
                path: { dataset_id: datasetId },
                throwOnError: true,
                signal: expect.any(AbortSignal)
            })
        );
    });

    it('disables the query when enabled is false', () => {
        const createQuerySpy = vi.spyOn(tanstackQuery, 'createQuery');

        useEvaluationRuns(() => ({ datasetId: 'dataset-1', enabled: false }));

        const optionsArg = createQuerySpy.mock.calls[0][0]() as CreateQueryOptions;

        expect(optionsArg.enabled).toBe(false);
    });

    it('returns the result of createQuery', () => {
        const result = useEvaluationRuns(() => ({ datasetId: 'dataset-3' }));

        expect(result).toMatchObject({ data: [], isSuccess: true });
    });
});
