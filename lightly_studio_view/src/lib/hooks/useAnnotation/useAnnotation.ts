import { type AnnotationUpdateInput } from '#lib/api/lightly_studio_local/index.ts';
import {
    getAnnotationOptions,
    readAnnotationLabelsOptions
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery, useQueryClient } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { useUpdateAnnotationsMutation } from '../useUpdateAnnotationsMutation/useUpdateAnnotationsMutation';
import { useImageAnnotationCountsQueryKey } from '../useImageAnnotationCounts/useImageAnnotationCounts';
import type { EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';

export const useAnnotation = (
    getParams: () => {
        collectionId: string;
        annotationId: string;
        onUpdate?: () => void;
        enabled?: boolean;
    }
) => {
    const client = useQueryClient();

    const { updateAnnotations } = useUpdateAnnotationsMutation({
        getCollectionId: () => getParams().collectionId
    });

    const annotation = createQuery(() => ({
        ...getAnnotationOptions({
            path: {
                annotation_id: getParams().annotationId,
                collection_id: getParams().collectionId
            }
        }),
        enabled: getParams().enabled ?? true
    }));

    const refetch = () => {
        const params = getParams();
        client.invalidateQueries({
            queryKey: getAnnotationOptions({
                path: {
                    annotation_id: params.annotationId,
                    collection_id: params.collectionId
                }
            }).queryKey
        });
        client.invalidateQueries({
            queryKey: readAnnotationLabelsOptions({
                path: { collection_id: params.collectionId }
            }).queryKey
        });
        client.invalidateQueries({
            queryKey: useImageAnnotationCountsQueryKey
        });
        // Views draw the annotation from their parent's data, so refresh the parent too.
        params.onUpdate?.();
    };

    // Undo and redo need the failure, so they use this instead of `updateAnnotation`.
    const updateAnnotationOrThrow = async (
        input: AnnotationUpdateInput,
        options?: EditRequestOptions
    ) => {
        await updateAnnotations([input], undefined, options);
        refetch();
    };

    const updateAnnotation = async (input: AnnotationUpdateInput, options?: EditRequestOptions) => {
        try {
            await updateAnnotations([input], undefined, options);
            refetch();
            toast.success('Annotation updated successfully');
        } catch (error: unknown) {
            toast.error('Failed to update annotation:' + (error as Error).message);
        }
    };
    return {
        updateAnnotation,
        updateAnnotationOrThrow,
        annotation,
        refetch
    };
};
