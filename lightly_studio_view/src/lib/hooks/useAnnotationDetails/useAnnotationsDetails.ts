import type { AnnotationUpdateInput } from '#lib/api/lightly_studio_local/index.ts';
import {
    getAnnotationWithPayloadOptions,
    readAnnotationLabelsOptions
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery, useQueryClient } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { useUpdateAnnotationsMutation } from '../useUpdateAnnotationsMutation/useUpdateAnnotationsMutation';
import { useImageAnnotationCountsQueryKey } from '../useImageAnnotationCounts/useImageAnnotationCounts';

export const useAnnotationDetails = (
    getParams: () => { collectionId: string; annotationId: string }
) => {
    const getAnnotationOptions = () =>
        getAnnotationWithPayloadOptions({ path: { sample_id: getParams().annotationId } });
    const client = useQueryClient();

    const { updateAnnotations } = useUpdateAnnotationsMutation({
        getCollectionId: () => getParams().collectionId
    });
    const annotation = createQuery(getAnnotationOptions);

    const refetch = () => {
        client.invalidateQueries({ queryKey: getAnnotationOptions().queryKey });
        client.invalidateQueries({
            queryKey: readAnnotationLabelsOptions({
                path: { collection_id: getParams().collectionId }
            }).queryKey
        });
        client.invalidateQueries({
            queryKey: useImageAnnotationCountsQueryKey
        });
    };

    const updateAnnotation = async (input: AnnotationUpdateInput) => {
        try {
            await updateAnnotations([input]);
            refetch();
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
