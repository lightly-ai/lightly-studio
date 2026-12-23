import {
    getTracksQueryKey,
    startSequenceTrackMutation
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { getTickDetailsSequenceQueryKey } from '#lib/hooks/useTickDetails/getTickDetailsOptions.ts';
import { createMutation, useQueryClient } from '@tanstack/svelte-query';
import { useReversibleActions } from '#lib/hooks/useReversibleActions.ts';
import { toast } from 'svelte-sonner';
import { getSequenceTracksSequenceQueryKey } from '../FrameTimeline/sequenceTracksQueryKey';

interface Params {
    getDatasetId: () => string;
    getSequenceId: () => string;
    /** Refreshes the active tick after the cuboid joined its new track. */
    onStarted: () => Promise<unknown>;
}

/** Creates an object track from an untracked cuboid. */
export function useStartSequenceTrack({ getDatasetId, getSequenceId, onStarted }: Params) {
    const mutation = createMutation(() => startSequenceTrackMutation());
    const queryClient = useQueryClient();
    const { invalidateRedo } = useReversibleActions();
    let isStarting = false;

    async function handleStartTrack(annotationId: string): Promise<boolean> {
        if (isStarting) return false;
        isStarting = true;
        try {
            await mutation.mutateAsync({
                path: { dataset_id: getDatasetId(), sequence_id: getSequenceId() },
                body: { annotation_id: annotationId }
            });
        } catch {
            toast.error('Failed to start the track. Please try again.');
            return false;
        } finally {
            isStarting = false;
        }
        invalidateRedo();
        const sequence = { datasetId: getDatasetId(), sequenceId: getSequenceId() };
        void queryClient.invalidateQueries({
            queryKey: getSequenceTracksSequenceQueryKey(sequence)
        });
        // Track selects in the annotation details list the dataset tracks.
        void queryClient.invalidateQueries({
            queryKey: getTracksQueryKey({ path: { dataset_id: getDatasetId() } })
        });
        void queryClient.invalidateQueries({ queryKey: getTickDetailsSequenceQueryKey(sequence) });
        try {
            await onStarted();
        } catch {
            toast.error('Track started, but the workspace could not refresh. Please try again.');
        }
        return true;
    }

    return { handleStartTrack };
}
