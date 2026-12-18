import { useCreateCaption } from '#lib/hooks/useCreateCaption/useCreateCaption.ts';
import { useDeleteCaption } from '#lib/hooks/useDeleteCaption/useDeleteCaption.ts';

export const useCaptions = () => {
    const { createCaption } = useCreateCaption();
    const { deleteCaption } = useDeleteCaption();

    return {
        createCaption,
        deleteCaption
    };
};
