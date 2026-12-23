import { render } from '@testing-library/svelte';
import { QueryClient } from '@tanstack/svelte-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { TickDetailView } from '#lib/api/lightly_studio_local/types.gen.ts';
import { getTickDetailsSequenceQueryKey } from '#lib/hooks/useTickDetails/getTickDetailsOptions.ts';
import Harness from './InvalidatedTicksHarness.test.svelte';
import type { useMcapTickPrefetchScheduler } from './useMcapTickPrefetchScheduler.svelte';

const { getTickDetails } = vi.hoisted(() => ({
    getTickDetails: vi.fn<(request: TickRequest) => Promise<unknown>>()
}));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getTickDetails
}));
vi.mock('#lib/hooks/useTickData/getTickDataOptions.ts', () => ({
    getTickDataOptions: ({ seqNumber }: { seqNumber: number }) => ({
        queryKey: ['tick-data', seqNumber],
        queryFn: async () => ({})
    })
}));

interface TickRequest {
    path: { seq_number: number };
    signal: AbortSignal;
}

const ticks = [0, 1, 2].map((seq_number) => ({ seq_number, timestamp_ns: null }));
const allTicks = [{ startIndex: 0, endIndex: 2 }];
const sequenceKey = getTickDetailsSequenceQueryKey({
    datasetId: 'dataset-1',
    sequenceId: 'sequence-1'
});
/** The annotation state on the server. Each tick response holds it as the sample ID. */
let savedState: string;
let client: QueryClient;

const respond = async () => ({ data: { sample_id: savedState } });

async function renderBufferedSequence() {
    let scheduler!: ReturnType<typeof useMcapTickPrefetchScheduler>;
    const shown: string[] = [];
    const props = {
        client,
        ticks,
        currentTick: 0,
        onReady: (value: typeof scheduler) => (scheduler = value),
        onShow: (tick: number, details: TickDetailView) =>
            shown.push(`${tick}:${details.sample_id}`)
    };
    const view = render(Harness, { props });
    await vi.waitFor(() => expect(scheduler.bufferedRanges).toEqual(allTicks));
    return {
        shown,
        scheduler,
        goToTick: (currentTick: number) => view.rerender({ ...props, currentTick })
    };
}

describe('annotation changes in a buffered sequence', () => {
    beforeEach(() => {
        savedState = 'old';
        getTickDetails.mockReset().mockImplementation(respond);
        client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    });
    afterEach(() => client.clear());

    it('does not show the old annotations of a buffered tick', async () => {
        const { shown, goToTick } = await renderBufferedSequence();

        savedState = 'new';
        await client.invalidateQueries({ queryKey: sequenceKey, refetchType: 'none' });
        await goToTick(1);

        await vi.waitFor(() => expect(shown).toContain('1:new'));
        expect(shown).not.toContain('1:old');
    });

    it('buffers the changed ticks again', async () => {
        const { scheduler } = await renderBufferedSequence();
        getTickDetails.mockClear();

        savedState = 'new';
        await client.invalidateQueries({ queryKey: sequenceKey });
        await vi.waitFor(() =>
            expect(scheduler.bufferedRanges).toEqual([{ startIndex: 0, endIndex: 0 }])
        );

        await vi.waitFor(() => expect(scheduler.bufferedRanges).toEqual(allTicks));
        const requestedTicks = getTickDetails.mock.calls.map(([{ path }]) => path.seq_number);
        expect(requestedTicks.sort()).toEqual([0, 1, 2]);
        expect(scheduler.errors.size).toBe(0);
    });

    it('does not show old annotations after the user leaves a tick during its refetch', async () => {
        const { shown, goToTick } = await renderBufferedSequence();

        savedState = 'new';
        getTickDetails.mockImplementationOnce(
            ({ signal }) =>
                new Promise((_, reject) =>
                    signal.addEventListener('abort', () => reject(signal.reason))
                )
        );
        void client.invalidateQueries({ queryKey: sequenceKey });
        await goToTick(1);
        await vi.waitFor(() => expect(shown).toContain('1:new'));
        shown.length = 0;
        await goToTick(0);

        await vi.waitFor(() => expect(shown).toContain('0:new'));
        expect(shown).not.toContain('0:old');
    });
});
