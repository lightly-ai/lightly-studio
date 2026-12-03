import type { TickDetailView } from '$lib/api/lightly_studio_local/types.gen';
import { createQuery, useQueryClient, type CreateQueryResult } from '@tanstack/svelte-query';
import { getTickDetailsOptions } from './getTickDetailsOptions';

interface UseTickDetailsReturn {
    tickDetails: CreateQueryResult<TickDetailView, Error>;
    /** Whether the shown details are cached details that an edit invalidated and that load again. */
    readonly isOutdated: boolean;
}

/**
 * Fetches the channel locators and annotations for one tick of a sequence.
 *
 * If the 3D cuboids cannot be mapped to `displayFrameId`, e.g. at a gap in `/tf`, the tick
 * is loaded with each cuboid in its own frame instead, which the `frame_id` of each cuboid
 * shows.
 */
export const useTickDetails = ({
    getDatasetId,
    getSequenceId,
    getSeqNumber,
    getDisplayFrameId = () => undefined
}: {
    getDatasetId: () => string;
    getSequenceId: () => string;
    getSeqNumber: () => number;
    /** Frame to express the 3D cuboids in. Omit to keep each cuboid in its own frame. */
    getDisplayFrameId?: () => string | undefined;
}): UseTickDetailsReturn => {
    const queryClient = useQueryClient();
    const getOptions = () =>
        getTickDetailsOptions({
            datasetId: getDatasetId(),
            sequenceId: getSequenceId(),
            seqNumber: getSeqNumber(),
            displayFrameId: getDisplayFrameId()
        });
    const tickDetails = createQuery(() => ({
        ...getOptions(),
        enabled: Boolean(getDatasetId()) && Boolean(getSequenceId()),
        placeholderData: (previous: TickDetailView | undefined) => previous
    }));

    return {
        tickDetails,
        get isOutdated() {
            // The fetch state is reactive, so the flag updates when the new details load.
            if (!tickDetails.isFetching) return false;
            return queryClient.getQueryState(getOptions().queryKey)?.isInvalidated === true;
        }
    };
};
