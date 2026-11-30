import {
    createCaption as createCaptionRequest,
    type CaptionCreateInput,
    type CreateCaptionResponse
} from '$lib/api/lightly_studio_local';
import { useReversibleActions } from '$lib/hooks/useReversibleActions';

export const useCreateCaption = () => {
    const { invalidateRedo } = useReversibleActions();

    const createCaption = async (inputs: CaptionCreateInput): Promise<CreateCaptionResponse> => {
        const { data } = await createCaptionRequest({
            body: inputs,
            throwOnError: true
        });
        invalidateRedo();
        return data;
    };

    return {
        createCaption
    };
};
