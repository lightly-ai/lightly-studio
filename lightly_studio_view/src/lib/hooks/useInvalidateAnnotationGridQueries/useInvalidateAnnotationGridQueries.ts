import { useQueryClient } from '@tanstack/svelte-query';
import { getAnnotationsInfiniteQueryKeyPrefix } from '$lib/hooks/useAnnotationsInfinite/createAnnotationsInfiniteOptions';
import { getFramesInfiniteQueryKeyPrefix } from '$lib/hooks/useFrames/getFramesInfiniteQueryKeyPrefix';
import { getImagesInfiniteQueryKeyPrefix } from '$lib/hooks/useImagesInfinite/createImagesInfiniteOptions';

export const getSamplingPreviewCountKey = (collectionId: string) =>
    ['sampling-preview-match-count', collectionId] as const;

const preselectionKey = (collectionId: string) => [
    { _id: 'countSamplingPreselection', path: { collection_id: collectionId } }
];

export const getAnnotationGridQueryKeyPrefixes = (collectionId: string) => [
    getImagesInfiniteQueryKeyPrefix(collectionId),
    getFramesInfiniteQueryKeyPrefix(collectionId),
    getAnnotationsInfiniteQueryKeyPrefix(collectionId),
    getSamplingPreviewCountKey(collectionId),
    preselectionKey(collectionId)
];

export const useInvalidateAnnotationGridQueries = () => {
    const client = useQueryClient();

    return (collectionId: string) => {
        // Invalidation reuses a pending first count, which may have read the grid before the edit.
        void client.cancelQueries({ queryKey: getSamplingPreviewCountKey(collectionId) });
        void client.cancelQueries({ queryKey: preselectionKey(collectionId) });
        for (const queryKey of getAnnotationGridQueryKeyPrefixes(collectionId)) {
            client.invalidateQueries({ queryKey });
        }
    };
};
