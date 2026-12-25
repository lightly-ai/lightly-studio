import { vi } from 'vitest';
import { QueryClient } from '@tanstack/svelte-query';
import { countOptions } from './samplingViewCounts';

const { getAllVideos } = vi.hoisted(() => ({ getAllVideos: vi.fn() }));
vi.mock('#lib/api/lightly_studio_local/index.ts', () => ({ getAllVideos }));

const view = {
    mode: 'video' as const,
    collection_id: 'videos',
    filter: {
        duration_s: { min: 2, max: 10 },
        sample_filter: { sample_ids: ['a', 'b'], tag_ids: ['review'] }
    },
    text_embedding: [1, 0]
};

beforeEach(() => {
    getAllVideos.mockReset();
});

it('counts preview videos only within the current selection and search', async () => {
    getAllVideos.mockResolvedValue({ data: { total_count: 1 } });
    const count = await new QueryClient().fetchQuery(countOptions(view, { ids: ['b', 'c'] }));
    expect(count).toBe(1);
    expect(getAllVideos.mock.lastCall![0]).toMatchObject({
        path: { collection_id: view.collection_id },
        query: { limit: 1 },
        body: {
            text_embedding: view.text_embedding,
            filter: {
                duration_s: view.filter.duration_s,
                sample_filter: { sample_ids: ['b'], tag_ids: ['review'] }
            }
        }
    });
});

it('returns zero for disjoint video IDs without sending an empty filter', async () => {
    const count = await new QueryClient().fetchQuery(countOptions(view, { ids: ['other'] }));
    expect(count).toBe(0);
    expect(getAllVideos).not.toHaveBeenCalled();
});

it('counts videos missing a numeric value without dropping the selection', async () => {
    getAllVideos.mockResolvedValue({ data: { total_count: 2 } });
    const count = await new QueryClient().fetchQuery(countOptions(view, { missingField: 'score' }));
    expect(count).toBe(2);
    expect(getAllVideos.mock.lastCall![0].body.filter.sample_filter).toEqual({
        ...view.filter.sample_filter,
        metadata_filters: [{ key: 'score', op: 'in', value: [null] }]
    });
});
