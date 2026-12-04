interface EgoPositionKey {
    datasetId: string;
    sequenceId: string;
    referenceFrameId: string;
    egoFrameId: string;
}

interface PreviousQuery {
    queryKey: readonly {
        path?: { dataset_id?: string; sequence_id?: string };
        query?: { target_frame_id?: string; ego_frame_id?: string };
    }[];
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
    const isSameSequence =
        previousKey?.path?.dataset_id === key.datasetId &&
        previousKey?.path?.sequence_id === key.sequenceId;
    const isSameFrames =
        previousKey?.query?.target_frame_id === key.referenceFrameId &&
        previousKey?.query?.ego_frame_id === key.egoFrameId;
    return isSameSequence && isSameFrames ? previous : undefined;
}
