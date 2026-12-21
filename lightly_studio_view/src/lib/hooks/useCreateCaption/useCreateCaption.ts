import { type CaptionCreateInput, type CreateCaptionResponse } from '$lib/api/lightly_studio_local';
import { createCaptionMutation } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { createMutation } from '@tanstack/svelte-query';
import { useReversibleActions, type EditRequestOptions } from '$lib/hooks/useReversibleActions';

export const useCreateCaption = () => {
    const mutation = createMutation(() => createCaptionMutation());
    const { invalidateRedo } = useReversibleActions();

    const createCaption = async (
        inputs: CaptionCreateInput,
        options: EditRequestOptions = {}
    ): Promise<CreateCaptionResponse> => {
        const data = await mutation.mutateAsync({ body: inputs });
        if (!options.fromHistory) invalidateRedo();
        return data;
    };

    return {
        createCaption
    };
};
