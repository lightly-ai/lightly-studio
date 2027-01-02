import { render, waitFor } from '@testing-library/svelte';
import { expect, it, vi } from 'vitest';
import { getAdjacentSamples } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { useAdjacentMcapSequences } from './useAdjacentMcapSequences';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getAdjacentSamples: vi.fn(async ({ path }) => ({
        data: { next_sample_id: `after-${path.sample_id}` }
    }))
}));

it('requests the neighbours of the new sequence when it changes in place', async () => {
    const params = $state({ sampleId: 'sequence-1', collectionId: 'collection-1' });
    let hook!: ReturnType<typeof useAdjacentMcapSequences>;
    render(QueryHarness, { setup: () => (hook = useAdjacentMcapSequences(() => params)) });
    await waitFor(() => expect(hook.query.data?.next_sample_id).toBe('after-sequence-1'));

    params.sampleId = 'sequence-2';

    await waitFor(() => expect(hook.query.data?.next_sample_id).toBe('after-sequence-2'));
    expect(getAdjacentSamples).toHaveBeenCalledTimes(2);
});
