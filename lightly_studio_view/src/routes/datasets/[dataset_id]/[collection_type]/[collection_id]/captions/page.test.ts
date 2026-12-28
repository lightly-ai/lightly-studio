import { render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import { readCollection, readSamples } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import CaptionsPage from './+page.svelte';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    readCollection: vi.fn(),
    readSamples: vi.fn(),
    readTags: vi.fn().mockResolvedValue({ data: [] })
}));

const getRequestedCollectionIds = () =>
    vi.mocked(readSamples).mock.calls.map(([{ path }]) => path.collection_id);

describe('captions +page.svelte', () => {
    beforeEach(() => {
        vi.mocked(readCollection).mockImplementation((async ({ path }) => ({
            data: { collection_id: path.collection_id }
        })) as typeof readCollection);
        // The request stays open, so the page keeps its loading state.
        vi.mocked(readSamples)
            .mockReset()
            .mockReturnValue(new Promise(() => {}) as never);
    });

    it('loads the captions of the collection in the URL', async () => {
        page.params = { collection_id: 'collection-1' };
        render(QueryHarness, { component: CaptionsPage as never });

        expect(screen.getByText('Loading samples...')).toBeInTheDocument();
        await waitFor(() => expect(getRequestedCollectionIds()).toEqual(['collection-1']));

        page.params = { collection_id: 'collection-2' };

        await waitFor(() =>
            expect(getRequestedCollectionIds()).toEqual(['collection-1', 'collection-2'])
        );
    });
});
