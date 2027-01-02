import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { McapSequenceFilter } from '#lib/api/lightly_studio_local/types.gen.ts';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    getMcapSequenceSampleIds: vi.fn()
}));

import { getMcapSequenceSampleIds } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { fetchSampleIdsForMcapSequences } from './fetchSampleIdsForMcapSequences';

type SampleIdsResult = Awaited<ReturnType<typeof getMcapSequenceSampleIds>>;

const mockResponse = (data: string[] | undefined) =>
    vi.mocked(getMcapSequenceSampleIds).mockResolvedValue({ data } as SampleIdsResult);

describe('fetchSampleIdsForMcapSequences', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('requests the sample ids of the collection with the filter', async () => {
        const filter: McapSequenceFilter = {
            filter_type: 'mcap_sequence',
            sample_filter: { tag_ids: ['tag-1'] }
        };
        mockResponse(['s1', 's2']);

        const sampleIds = await fetchSampleIdsForMcapSequences('collection-1', filter);

        expect(sampleIds).toEqual(['s1', 's2']);
        expect(getMcapSequenceSampleIds).toHaveBeenCalledWith({
            path: { collection_id: 'collection-1' },
            body: { filter },
            throwOnError: true
        });
    });

    it('returns no sample ids when the response has no data', async () => {
        mockResponse(undefined);

        expect(await fetchSampleIdsForMcapSequences('collection-1', null)).toEqual([]);
    });
});
