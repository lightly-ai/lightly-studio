import { updateParentTrackMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { useReversibleActions } from '#lib/hooks/useReversibleActions.ts';
import { createMutation } from '@tanstack/svelte-query';

interface Params {
    getDatasetId: () => string;
}

interface UseUpdateTrackMutationReturn {
    updateParentTrack: (trackId: string, parentTrackId: string | null) => Promise<void>;
    readonly isPending: boolean;
}

export function useUpdateTrackMutation({ getDatasetId }: Params): UseUpdateTrackMutationReturn {
    const mutation = createMutation(() => updateParentTrackMutation());
    const { invalidateRedo } = useReversibleActions();

    async function updateParentTrack(trackId: string, parentTrackId: string | null): Promise<void> {
        const datasetId = getDatasetId();
        await mutation.mutateAsync({
            path: { dataset_id: datasetId, track_id: trackId },
            body: { parent_object_track_id: parentTrackId }
        });
        invalidateRedo();
    }

    return {
        updateParentTrack,
        get isPending() {
            return mutation.isPending;
        }
    };
}
