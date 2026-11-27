import type { QueryClient } from '@tanstack/svelte-query';
import { getSequenceTracksSequenceQueryKey } from './sequenceTracksQueryKey';

/** A partial query key that matches the track quality query of one sequence. */
export const getTrackQualitySequenceQueryKey = ({
    datasetId,
    sequenceId
}: {
    datasetId: string;
    sequenceId: string;
}) => [{ _id: 'getTrackQuality', path: { dataset_id: datasetId, sequence_id: sequenceId } }];

/** Refreshes everything derived from the tracks of one sequence: the coverage and the quality. */
export async function invalidateSequenceTrackQueries(
    queryClient: QueryClient,
    sequence: { datasetId: string; sequenceId: string }
): Promise<void> {
    await Promise.all([
        queryClient.invalidateQueries({ queryKey: getSequenceTracksSequenceQueryKey(sequence) }),
        queryClient.invalidateQueries({ queryKey: getTrackQualitySequenceQueryKey(sequence) })
    ]);
}
