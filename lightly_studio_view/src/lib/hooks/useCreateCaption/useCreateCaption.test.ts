import { beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/svelte-query';
import { render } from '@testing-library/svelte';
import UseCreateCaptionHarness from './UseCreateCaptionHarness.test.svelte';
import { useCreateCaption } from './useCreateCaption';

const { createCaptionRequest, invalidateRedo } = vi.hoisted(() => ({
    createCaptionRequest: vi.fn(),
    invalidateRedo: vi.fn()
}));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    createCaption: createCaptionRequest
}));
vi.mock('#lib/hooks/useReversibleActions.ts', () => ({
    useReversibleActions: () => ({ invalidateRedo })
}));

const inputs = { parent_sample_id: 'parent', text: 'text' };

describe('useCreateCaption', () => {
    let queryClient: QueryClient;
    let createCaption: ReturnType<typeof useCreateCaption>['createCaption'];
    let unmount: () => void;

    beforeEach(() => {
        vi.clearAllMocks();
        queryClient = new QueryClient();
        ({ unmount } = render(UseCreateCaptionHarness, {
            client: queryClient,
            onReady: (ready) => (createCaption = ready)
        }));
    });

    it('returns the created caption and clears the redo history', async () => {
        createCaptionRequest.mockResolvedValue({ data: { sample_id: 'caption-1' } });

        const created = await createCaption(inputs);

        expect(created).toEqual({ sample_id: 'caption-1' });
        expect(createCaptionRequest).toHaveBeenCalledWith(
            expect.objectContaining({ body: inputs, throwOnError: true })
        );
        expect(invalidateRedo).toHaveBeenCalledOnce();
    });

    it('keeps the redo history after a create that an undo or a redo sends', async () => {
        createCaptionRequest.mockResolvedValue({ data: { sample_id: 'caption-1' } });

        await createCaption(inputs, { fromHistory: true });

        expect(createCaptionRequest).toHaveBeenCalledOnce();
        expect(invalidateRedo).not.toHaveBeenCalled();
    });

    it('keeps the redo history when the request fails', async () => {
        createCaptionRequest.mockRejectedValue(new Error('boom'));

        await expect(createCaption(inputs)).rejects.toThrow('boom');

        expect(invalidateRedo).not.toHaveBeenCalled();
    });

    it('sends the request as a mutation', async () => {
        createCaptionRequest.mockResolvedValue({ data: { sample_id: 'caption-1' } });

        await createCaption(inputs);

        const mutations = queryClient.getMutationCache().getAll();
        expect(mutations).toHaveLength(1);
        expect(mutations[0].state.status).toBe('success');
    });

    it('still works after the component that created it is gone', async () => {
        createCaptionRequest.mockResolvedValue({ data: { sample_id: 'caption-1' } });
        unmount();

        const created = await createCaption(inputs, { fromHistory: true });

        expect(created).toEqual({ sample_id: 'caption-1' });
        expect(queryClient.getMutationCache().getAll()).toHaveLength(1);
    });
});
