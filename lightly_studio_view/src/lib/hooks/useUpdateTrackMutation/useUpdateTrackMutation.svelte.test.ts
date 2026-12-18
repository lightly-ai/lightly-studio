import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useUpdateTrackMutation } from './useUpdateTrackMutation.svelte';

const { mutateAsync, invalidateRedo } = vi.hoisted(() => ({
    mutateAsync: vi.fn(),
    invalidateRedo: vi.fn()
}));

vi.mock('@tanstack/svelte-query', () => ({
    createMutation: () => ({ mutateAsync })
}));
vi.mock('#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts', () => ({
    updateParentTrackMutation: () => ({})
}));
vi.mock('#lib/hooks/useReversibleActions.ts', () => ({
    useReversibleActions: () => ({ invalidateRedo })
}));

describe('useUpdateTrackMutation', () => {
    beforeEach(() => {
        vi.resetAllMocks();
        mutateAsync.mockResolvedValue({});
    });

    it('clears the redo history after the parent track was updated', async () => {
        const { updateParentTrack } = useUpdateTrackMutation({ getDatasetId: () => 'dataset-1' });

        await updateParentTrack('track-1', 'track-2');

        expect(mutateAsync).toHaveBeenCalledWith({
            path: { dataset_id: 'dataset-1', track_id: 'track-1' },
            body: { parent_object_track_id: 'track-2' }
        });
        expect(invalidateRedo).toHaveBeenCalledOnce();
    });

    it('keeps the redo history when the update fails', async () => {
        mutateAsync.mockRejectedValue(new Error('409'));
        const { updateParentTrack } = useUpdateTrackMutation({ getDatasetId: () => 'dataset-1' });

        await expect(updateParentTrack('track-1', null)).rejects.toThrow();

        expect(invalidateRedo).not.toHaveBeenCalled();
    });
});
