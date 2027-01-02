import { getAnnotationSampleIds } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import type { AnnotationsFilter } from '#lib/api/lightly_studio_local/types.gen.ts';

export async function fetchSampleIdsForAnnotations(
    collectionId: string,
    filter: AnnotationsFilter | undefined
): Promise<string[]> {
    const { data } = await getAnnotationSampleIds({
        path: { collection_id: collectionId },
        body: { filters: filter },
        // A failed request must reach the error toast, not select no annotations.
        throwOnError: true
    });
    return data ?? [];
}
