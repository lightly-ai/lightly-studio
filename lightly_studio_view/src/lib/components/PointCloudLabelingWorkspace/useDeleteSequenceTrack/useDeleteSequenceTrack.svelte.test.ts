import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useDeleteSequenceTrack } from './useDeleteSequenceTrack.svelte';

const { mutateAsync, invalidateQueries, invalidateRedo } = vi.hoisted(() => ({
    mutateAsync: vi.fn(),
    invalidateQueries: vi.fn(),
    invalidateRedo: vi.fn()
}));

vi.mock('@tanstack/svelte-query', () => ({
    createMutation: () => ({ mutateAsync }),
    useQueryClient: () => ({ invalidateQueries })
}));
vi.mock('#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts', () => ({
    deleteSequenceTrackMutation: () => ({})
}));
vi.mock('#lib/hooks/useReversibleActions.ts', () => ({
    useReversibleActions: () => ({ invalidateRedo })
}));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

describe('useDeleteSequenceTrack', () => {
    const onDeleted = vi.fn();
    const params = {
        getDatasetId: () => 'dataset-1',
        getSequenceId: () => 'sequence-1',
        onDeleted
    };
    const deleteParams = { trackId: 'track-1', annotationSourceId: 'source-1' };

    beforeEach(() => {
        vi.resetAllMocks();
        mutateAsync.mockResolvedValue({});
        onDeleted.mockResolvedValue(undefined);
    });

    it('clears the redo history after the track was deleted', async () => {
        const deleted = await useDeleteSequenceTrack(params).handleDeleteTrack(deleteParams);

        expect(deleted).toBe(true);
        expect(invalidateRedo).toHaveBeenCalledOnce();
    });

    it('keeps the redo history when deleting the track fails', async () => {
        mutateAsync.mockRejectedValue(new Error('409'));

        const deleted = await useDeleteSequenceTrack(params).handleDeleteTrack(deleteParams);

        expect(deleted).toBe(false);
        expect(invalidateRedo).not.toHaveBeenCalled();
    });
});
