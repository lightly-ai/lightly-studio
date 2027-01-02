import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useExtendSequenceTrack } from './useExtendSequenceTrack.svelte';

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
    extendSequenceTrackMutation: () => ({})
}));
vi.mock('#lib/hooks/useReversibleActions.ts', () => ({
    useReversibleActions: () => ({ invalidateRedo })
}));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

describe('useExtendSequenceTrack', () => {
    const onExtended = vi.fn();
    const params = {
        getDatasetId: () => 'dataset-1',
        getSequenceId: () => 'sequence-1',
        onExtended
    };
    const extendParams = {
        trackId: 'track-1',
        annotationSourceId: 'source-1',
        startSeqNumber: 1,
        endSeqNumber: 4
    };

    beforeEach(() => {
        vi.resetAllMocks();
        mutateAsync.mockResolvedValue({});
        onExtended.mockResolvedValue(undefined);
    });

    it('clears the redo history after the track was extended', async () => {
        const extended = await useExtendSequenceTrack(params).handleExtendTrack(extendParams);

        expect(extended).toBe(true);
        expect(invalidateRedo).toHaveBeenCalledOnce();
    });

    it('keeps the redo history when extending the track fails', async () => {
        mutateAsync.mockRejectedValue(new Error('409'));

        const extended = await useExtendSequenceTrack(params).handleExtendTrack(extendParams);

        expect(extended).toBe(false);
        expect(invalidateRedo).not.toHaveBeenCalled();
    });
});
