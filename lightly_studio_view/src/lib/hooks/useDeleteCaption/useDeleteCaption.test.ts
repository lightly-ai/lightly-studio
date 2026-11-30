import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useDeleteCaption } from './useDeleteCaption';

const { mutateAsync, invalidateRedo } = vi.hoisted(() => ({
    mutateAsync: vi.fn(),
    invalidateRedo: vi.fn()
}));
vi.mock('@tanstack/svelte-query', () => ({ createMutation: () => ({ mutateAsync }) }));
vi.mock('$lib/hooks/useReversibleActions', () => ({
    useReversibleActions: () => ({ invalidateRedo })
}));

describe('useDeleteCaption', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('deletes the caption and clears the redo history', async () => {
        mutateAsync.mockResolvedValue(undefined);
        const { deleteCaption } = useDeleteCaption();

        await deleteCaption('caption-1');

        expect(mutateAsync).toHaveBeenCalledWith({ path: { sample_id: 'caption-1' } });
        expect(invalidateRedo).toHaveBeenCalledOnce();
    });

    it('keeps the redo history when the request fails', async () => {
        mutateAsync.mockRejectedValue(new Error('boom'));
        const { deleteCaption } = useDeleteCaption();

        await expect(deleteCaption('caption-1')).rejects.toThrow('boom');

        expect(invalidateRedo).not.toHaveBeenCalled();
    });
});
