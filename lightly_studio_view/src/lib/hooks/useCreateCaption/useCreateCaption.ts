import {
    createCaption as createCaptionRequest,
    type CaptionCreateInput,
    type CreateCaptionResponse
} from '#lib/api/lightly_studio_local/index.ts';
import { useReversibleActions, type EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';

export const useCreateCaption = () => {
    const { invalidateRedo } = useReversibleActions();

    const createCaption = async (
        inputs: CaptionCreateInput,
        options: EditRequestOptions = {}
    ): Promise<CreateCaptionResponse> => {
        const { data } = await createCaptionRequest({
            body: inputs,
            throwOnError: true
        });
        if (!options.fromHistory) invalidateRedo();
        return data;
    };

    return {
        createCaption
    };
};
