import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useCaption } from './useCaption';

const { mutateAsync, invalidateRedo } = vi.hoisted(() => ({
    mutateAsync: vi.fn(),
    invalidateRedo: vi.fn()
}));
vi.mock('#lib/hooks/useReversibleActions.ts', () => ({
    useReversibleActions: () => ({ invalidateRedo })
}));
vi.mock('@tanstack/svelte-query', () => ({ createMutation: () => ({ mutateAsync }) }));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

const { toast } = await import('svelte-sonner');

describe('useCaption', () => {
    beforeEach(() => {
        invalidateRedo.mockClear();
    });

    it('sends the new text as a structured update body', async () => {
        const onUpdate = vi.fn();
        const { updateCaptionText } = useCaption(() => ({ sampleId: 'sample-1', onUpdate }));

        await updateCaptionText('new text');

        expect(mutateAsync).toHaveBeenCalledWith({
            path: { sample_id: 'sample-1' },
            body: { text: 'new text' }
        });
        expect(onUpdate).toHaveBeenCalledWith();
    });

    it('completes the update for the caption that it started with', async () => {
        const params = { sampleId: 'sample-1', onUpdate: vi.fn() };
        const { onUpdate } = params;
        const { updateCaptionText } = useCaption(() => params);

        const pending = updateCaptionText('new text');
        Object.assign(params, { sampleId: 'sample-2', onUpdate: vi.fn() });
        await pending;

        expect(mutateAsync).toHaveBeenLastCalledWith(
            expect.objectContaining({ path: { sample_id: 'sample-1' } })
        );
        expect(onUpdate).toHaveBeenCalledOnce();
        expect(params.onUpdate).not.toHaveBeenCalled();
    });

    it('reports a failed update as an error toast', async () => {
        mutateAsync.mockRejectedValueOnce(new Error('boom'));
        const { updateCaptionText } = useCaption(() => ({ sampleId: 'sample-1' }));

        await updateCaptionText('new text');

        expect(toast.error).toHaveBeenCalledWith('Failed to update caption: boom');
    });

    it('clears the redo history after a successful update only', async () => {
        const { updateCaptionText } = useCaption(() => ({ sampleId: 'sample-1' }));

        mutateAsync.mockRejectedValueOnce(new Error('boom'));
        await updateCaptionText('new text');
        expect(invalidateRedo).not.toHaveBeenCalled();

        await updateCaptionText('new text');
        expect(invalidateRedo).toHaveBeenCalledOnce();
    });
});
