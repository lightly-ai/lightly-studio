import { render, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getAdjacentSamples } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { useAdjacentSamples } from './useAdjacentSamples';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({ getAdjacentSamples: vi.fn() }));

type Params = ReturnType<Parameters<typeof useAdjacentSamples>[0]>;

const body: Params['body'] = {
    sample_type: 'video',
    collection_id: 'collection-1',
    filters: { filter_type: 'video', sample_filter: {} }
};

const renderHook = (getParams: () => Params) => {
    let hook!: ReturnType<typeof useAdjacentSamples>;
    render(QueryHarness, { setup: () => (hook = useAdjacentSamples(getParams)) });
    return hook;
};

describe('useAdjacentSamples', () => {
    beforeEach(() => {
        vi.mocked(getAdjacentSamples)
            .mockReset()
            .mockImplementation((async ({ path }) => ({
                data: { next_sample_id: `after-${path.sample_id}` }
            })) as typeof getAdjacentSamples);
    });

    it('requests the neighbours of the new sample when the params change in place', async () => {
        const params = $state<Params>({ sampleId: 'sample-1', body });
        const { query } = renderHook(() => params);
        await waitFor(() => expect(query.data?.next_sample_id).toBe('after-sample-1'));

        params.sampleId = 'sample-2';

        await waitFor(() => expect(query.data?.next_sample_id).toBe('after-sample-2'));
        expect(getAdjacentSamples).toHaveBeenCalledTimes(2);
        expect(getAdjacentSamples).toHaveBeenLastCalledWith(
            expect.objectContaining({ path: { sample_id: 'sample-2' }, body })
        );
    });

    it('sends no request while it is disabled', async () => {
        const params = $state<Params>({ sampleId: 'sample-1', body, enabled: false });
        const { query } = renderHook(() => params);
        expect(query.fetchStatus).toBe('idle');
        expect(getAdjacentSamples).not.toHaveBeenCalled();

        params.enabled = true;

        await waitFor(() => expect(getAdjacentSamples).toHaveBeenCalledOnce());
    });
});
