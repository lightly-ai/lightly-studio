import { afterEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/lightly_studio_local/client.gen.ts';
import { fetchSampleIdsForImages } from './fetchSampleIdsForImages';

const originalConfig = client.getConfig();

describe('fetchSampleIdsForImages', () => {
    afterEach(() => {
        client.setConfig(originalConfig);
    });

    it('rejects when the server refuses the filter', async () => {
        const response = Response.json({ error: 'Refused.' }, { status: 400 });
        client.setConfig({
            baseUrl: 'http://localhost',
            fetch: vi.fn().mockResolvedValue(response)
        });

        await expect(fetchSampleIdsForImages('collection-1', null)).rejects.toThrow('Refused.');
    });
});
