import { deleteCaptionMutation } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { createMutation } from '@tanstack/svelte-query';
import { useReversibleActions } from '$lib/hooks/useReversibleActions';

export const useDeleteCaption = () => {
    const mutation = createMutation(() => deleteCaptionMutation());
    const { invalidateRedo } = useReversibleActions();

    const deleteCaption = async (sampleId: string): Promise<void> => {
        await mutation.mutateAsync({
            path: {
                sample_id: sampleId
            }
        });
        invalidateRedo();
    };

    return {
        deleteCaption
    };
};
