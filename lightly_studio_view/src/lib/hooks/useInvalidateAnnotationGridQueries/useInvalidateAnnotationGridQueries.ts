import { useQueryClient } from '@tanstack/svelte-query';
import { getAnnotationsInfiniteQueryKeyPrefix } from '#lib/hooks/useAnnotationsInfinite/createAnnotationsInfiniteOptions.ts';
import { getFramesInfiniteQueryKeyPrefix } from '#lib/hooks/useFrames/getFramesInfiniteQueryKeyPrefix.ts';
import { getImagesInfiniteQueryKeyPrefix } from '#lib/hooks/useImagesInfinite/createImagesInfiniteOptions.ts';

export const getSamplingViewCountKey = (collectionId: string) =>
    ['sampling-view-count', collectionId] as const;

const preselectionKey = (collectionId: string) => [
    { _id: 'countSamplingPreselection', path: { collection_id: collectionId } }
];

export const getAnnotationGridQueryKeyPrefixes = (collectionId: string) => [
    getImagesInfiniteQueryKeyPrefix(collectionId),
    [{ _id: 'getAllVideos', _infinite: true, path: { collection_id: collectionId } }],
    getFramesInfiniteQueryKeyPrefix(collectionId),
    getAnnotationsInfiniteQueryKeyPrefix(collectionId),
    getSamplingViewCountKey(collectionId),
    preselectionKey(collectionId)
];

export const useInvalidateAnnotationGridQueries = () => {
    const client = useQueryClient();

    return (collectionId: string) => {
        // Invalidation reuses a pending first count, which may have read the grid before the edit.
        void client.cancelQueries({ queryKey: getSamplingViewCountKey(collectionId) });
        void client.cancelQueries({ queryKey: preselectionKey(collectionId) });
        for (const queryKey of getAnnotationGridQueryKeyPrefixes(collectionId)) {
            client.invalidateQueries({ queryKey });
        }
    };
};
