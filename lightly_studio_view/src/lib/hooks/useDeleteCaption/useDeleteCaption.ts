import { deleteCaptionMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createMutation } from '@tanstack/svelte-query';
import { useReversibleActions, type EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';

export const useDeleteCaption = () => {
    const mutation = createMutation(() => deleteCaptionMutation());
    const { invalidateRedo } = useReversibleActions();

    const deleteCaption = async (
        sampleId: string,
        options: EditRequestOptions = {}
    ): Promise<void> => {
        await mutation.mutateAsync({
            path: {
                sample_id: sampleId
            }
        });
        if (!options.fromHistory) invalidateRedo();
    };

    return {
        deleteCaption
    };
};
