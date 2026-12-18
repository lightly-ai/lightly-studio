import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useCreateCaption } from './useCreateCaption';

const { createCaptionRequest, invalidateRedo } = vi.hoisted(() => ({
    createCaptionRequest: vi.fn(),
    invalidateRedo: vi.fn()
}));
vi.mock('#lib/api/lightly_studio_local/index.ts', () => ({ createCaption: createCaptionRequest }));
vi.mock('#lib/hooks/useReversibleActions.ts', () => ({
    useReversibleActions: () => ({ invalidateRedo })
}));

describe('useCreateCaption', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('returns the created caption and clears the redo history', async () => {
        createCaptionRequest.mockResolvedValue({ data: { sample_id: 'caption-1' } });
        const { createCaption } = useCreateCaption();

        const created = await createCaption({ parent_sample_id: 'parent', text: 'text' });

        expect(created).toEqual({ sample_id: 'caption-1' });
        expect(invalidateRedo).toHaveBeenCalledOnce();
    });

    it('keeps the redo history after a create that an undo or a redo sends', async () => {
        createCaptionRequest.mockResolvedValue({ data: { sample_id: 'caption-1' } });
        const { createCaption } = useCreateCaption();

        await createCaption({ parent_sample_id: 'parent', text: 'text' }, { fromHistory: true });

        expect(createCaptionRequest).toHaveBeenCalledOnce();
        expect(invalidateRedo).not.toHaveBeenCalled();
    });

    it('keeps the redo history when the request fails', async () => {
        createCaptionRequest.mockRejectedValue(new Error('boom'));
        const { createCaption } = useCreateCaption();

        await expect(createCaption({ parent_sample_id: 'parent', text: 'text' })).rejects.toThrow(
            'boom'
        );

        expect(invalidateRedo).not.toHaveBeenCalled();
    });
});
