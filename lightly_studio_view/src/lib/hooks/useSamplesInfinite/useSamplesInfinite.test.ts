import { render, waitFor } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SampleView } from '#lib/api/lightly_studio_local/index.ts';
import { readSamples } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { useSamplesInfinite } from './useSamplesInfinite.svelte';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({ readSamples: vi.fn() }));

const FIRST_PAGE_CURSOR = 0;
const SECOND_PAGE_CURSOR = 2;

const createPage = (sampleIds: string[], nextCursor: number | null = null) => ({
    data: sampleIds.map((sample_id) => ({ sample_id }) as SampleView),
    total_count: 3,
    total_caption_count: 3,
    nextCursor
});

const mockPages = (pages: Record<number, ReturnType<typeof createPage>>) => {
    vi.mocked(readSamples).mockImplementation((async ({ query }) => ({
        data: pages[query?.cursor ?? FIRST_PAGE_CURSOR]
    })) as typeof readSamples);
};

const renderHook = () => {
    let hook!: ReturnType<typeof useSamplesInfinite>;
    render(QueryHarness, {
        setup: () =>
            (hook = useSamplesInfinite(() => ({
                path: { collection_id: 'collection-1' },
                body: { filters: {} }
            })))
    });
    const getSampleIds = () => get(hook.data).map((sample) => sample.sample_id);
    return { hook, getSampleIds };
};

describe('useSamplesInfinite', () => {
    beforeEach(() => {
        vi.mocked(readSamples).mockReset();
    });

    it('adds the samples of the next page', async () => {
        mockPages({
            [FIRST_PAGE_CURSOR]: createPage(['sample-1', 'sample-2'], SECOND_PAGE_CURSOR),
            [SECOND_PAGE_CURSOR]: createPage(['sample-3'])
        });
        const { hook, getSampleIds } = renderHook();
        await waitFor(() => expect(getSampleIds()).toEqual(['sample-1', 'sample-2']));

        hook.loadMore();

        await waitFor(() => expect(getSampleIds()).toEqual(['sample-1', 'sample-2', 'sample-3']));
    });

    it('sends no request when there is no next page', async () => {
        mockPages({ [FIRST_PAGE_CURSOR]: createPage(['sample-1']) });
        const { hook, getSampleIds } = renderHook();
        await waitFor(() => expect(getSampleIds()).toEqual(['sample-1']));

        hook.loadMore();

        expect(hook.query.isFetching).toBe(false);
        expect(readSamples).toHaveBeenCalledOnce();
    });

    it('shows the new samples after a refresh', async () => {
        mockPages({ [FIRST_PAGE_CURSOR]: createPage(['sample-1']) });
        const { hook, getSampleIds } = renderHook();
        await waitFor(() => expect(getSampleIds()).toEqual(['sample-1']));
        mockPages({ [FIRST_PAGE_CURSOR]: createPage(['sample-2']) });

        await hook.refresh();

        await waitFor(() => expect(getSampleIds()).toEqual(['sample-2']));
    });
});
