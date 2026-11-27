import { QueryClient } from '@tanstack/svelte-query';
import { describe, expect, it, vi } from 'vitest';
import {
    getTrackQualitySequenceQueryKey,
    invalidateSequenceTrackQueries
} from './invalidateSequenceTrackQueries';
import { getSequenceTracksSequenceQueryKey } from './sequenceTracksQueryKey';

describe('invalidateSequenceTrackQueries', () => {
    it('invalidates the tracks and the track quality of the sequence', async () => {
        const queryClient = new QueryClient();
        const spy = vi.spyOn(queryClient, 'invalidateQueries');
        const sequence = { datasetId: 'dataset-1', sequenceId: 'sequence-1' };

        await invalidateSequenceTrackQueries(queryClient, sequence);

        expect(spy).toHaveBeenCalledTimes(2);
        expect(spy).toHaveBeenCalledWith({ queryKey: getSequenceTracksSequenceQueryKey(sequence) });
        expect(spy).toHaveBeenCalledWith({ queryKey: getTrackQualitySequenceQueryKey(sequence) });
    });

    it('builds the partial key of the track quality query', () => {
        expect(
            getTrackQualitySequenceQueryKey({ datasetId: 'dataset-1', sequenceId: 'sequence-1' })
        ).toEqual([
            {
                _id: 'getTrackQuality',
                path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1' }
            }
        ]);
    });
});
