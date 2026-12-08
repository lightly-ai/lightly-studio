interface EgoPositionKey {
    datasetId: string;
    sequenceId: string;
    referenceFrameId: string;
    egoFrameId: string;
}

interface PreviousQueryKey {
    path?: { dataset_id?: string; sequence_id?: string };
    query?: { target_frame_id?: string; ego_frame_id?: string };
}

interface PreviousQuery {
    queryKey: readonly PreviousQueryKey[];
}

/**
 * Keeps the position of the previous tick while the next one loads, but only in the same
 * sequence and frames. Another position would measure the range from the wrong point.
 */
export function keepPreviousTickPosition<T>(
    previous: T | undefined,
    previousQuery: PreviousQuery | undefined,
    key: EgoPositionKey
): T | undefined {
    const previousKey = previousQuery?.queryKey[0];
    const isSameSequenceAndFrames =
        isSameSequence(previousKey?.path, key) && isSameFrames(previousKey?.query, key);
    return isSameSequenceAndFrames ? previous : undefined;
}

function isSameSequence(
    path: PreviousQueryKey['path'],
    key: Pick<EgoPositionKey, 'datasetId' | 'sequenceId'>
): boolean {
    return path?.dataset_id === key.datasetId && path?.sequence_id === key.sequenceId;
}

function isSameFrames(
    query: PreviousQueryKey['query'],
    key: Pick<EgoPositionKey, 'referenceFrameId' | 'egoFrameId'>
): boolean {
    return (
        query?.target_frame_id === key.referenceFrameId && query?.ego_frame_id === key.egoFrameId
    );
}
