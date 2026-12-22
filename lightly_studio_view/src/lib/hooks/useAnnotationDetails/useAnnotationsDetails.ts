import type { AnnotationUpdateInput } from '#lib/api/lightly_studio_local/index.ts';
import {
    getAnnotationWithPayloadOptions,
    readAnnotationLabelsOptions
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery, useQueryClient } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { useUpdateAnnotationsMutation } from '../useUpdateAnnotationsMutation/useUpdateAnnotationsMutation';
import { useImageAnnotationCountsQueryKey } from '../useImageAnnotationCounts/useImageAnnotationCounts';

interface AnnotationDetailsParams {
    collectionId: string;
    annotationId: string;
}

const getAnnotationDetailsOptions = ({ annotationId }: AnnotationDetailsParams) =>
    getAnnotationWithPayloadOptions({ path: { sample_id: annotationId } });

export const useAnnotationDetails = (getParams: () => AnnotationDetailsParams) => {
    const client = useQueryClient();

    const { updateAnnotations } = useUpdateAnnotationsMutation({
        getCollectionId: () => getParams().collectionId
    });
    const annotation = createQuery(() => getAnnotationDetailsOptions(getParams()));

    const invalidateAnnotation = (params: AnnotationDetailsParams) => {
        client.invalidateQueries({ queryKey: getAnnotationDetailsOptions(params).queryKey });
        client.invalidateQueries({
            queryKey: readAnnotationLabelsOptions({
                path: { collection_id: params.collectionId }
            }).queryKey
        });
        client.invalidateQueries({
            queryKey: useImageAnnotationCountsQueryKey
        });
    };
    const refetch = () => invalidateAnnotation(getParams());

    const updateAnnotation = async (input: AnnotationUpdateInput) => {
        // The page can show another annotation when the update ends.
        const params = getParams();
        try {
            await updateAnnotations([input]);
            invalidateAnnotation(params);
            toast.success('Annotation updated successfully');
        } catch (error: unknown) {
            toast.error('Failed to update annotation:' + (error as Error).message);
        }
    };
    return {
        updateAnnotation,
        annotation,
        refetch
    };
};
