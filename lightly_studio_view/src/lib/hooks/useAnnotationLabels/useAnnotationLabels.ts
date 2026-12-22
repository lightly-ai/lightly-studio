import { readAnnotationLabelsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery } from '@tanstack/svelte-query';

export const useAnnotationLabels = (getParams: () => { collectionId: string }) => {
    return createQuery(() =>
        readAnnotationLabelsOptions({
            path: { collection_id: getParams().collectionId }
        })
    );
};
