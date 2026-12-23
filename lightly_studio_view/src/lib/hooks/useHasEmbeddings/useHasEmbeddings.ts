import { hasEmbeddingsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery, type CreateQueryResult } from '@tanstack/svelte-query';

export const useHasEmbeddings = (
    getParams: () => { collectionId: string }
): CreateQueryResult<boolean, Error> => {
    return createQuery(() =>
        hasEmbeddingsOptions({
            path: { collection_id: getParams().collectionId }
        })
    );
};
