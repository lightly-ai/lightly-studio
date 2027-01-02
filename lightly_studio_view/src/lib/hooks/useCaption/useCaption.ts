import { type UpdateCaptionData } from '#lib/api/lightly_studio_local/index.ts';
import { updateCaptionMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createMutation } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { useReversibleActions } from '#lib/hooks/useReversibleActions.ts';

export const useCaption = (getParams: () => { sampleId: string; onUpdate?: () => void }) => {
    const captionMutation = createMutation(() => updateCaptionMutation());
    const { invalidateRedo } = useReversibleActions();

    const mutateCaptionText = async (sampleId: string, text: string): Promise<void> => {
        await captionMutation.mutateAsync({
            path: {
                sample_id: sampleId
            } as UpdateCaptionData['path'],
            body: { text }
        });
        invalidateRedo();
    };

    const updateCaptionText = async (text: string) => {
        const { sampleId, onUpdate } = getParams();
        try {
            await mutateCaptionText(sampleId, text);
            toast.success('Caption updated successfully');
            onUpdate?.();
        } catch (error: unknown) {
            toast.error('Failed to update caption: ' + (error as Error).message);
        }
    };
    return {
        updateCaptionText
    };
};
