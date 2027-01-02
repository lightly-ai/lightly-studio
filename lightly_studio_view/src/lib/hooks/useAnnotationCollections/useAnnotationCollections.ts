import { readAnnotationCollectionsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import type { AnnotationCollectionView } from '#lib/api/lightly_studio_local/types.gen.ts';
import { createQuery, type CreateQueryResult } from '@tanstack/svelte-query';

export const useAnnotationCollections = (
    getParams: () => { collectionId?: string }
): CreateQueryResult<AnnotationCollectionView[], Error> => {
    return createQuery(() => {
        const { collectionId } = getParams();
        const options = readAnnotationCollectionsOptions({
            path: { collection_id: collectionId ?? '' }
        });
        return {
            ...options,
            enabled: Boolean(collectionId)
        };
    });
};
