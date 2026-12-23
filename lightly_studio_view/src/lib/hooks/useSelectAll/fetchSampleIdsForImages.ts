import { getImageSampleIds } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import type { ImageFilter } from '#lib/api/lightly_studio_local/types.gen.ts';

export async function fetchSampleIdsForImages(
    collectionId: string,
    filter: ImageFilter | null
): Promise<string[]> {
    const { data } = await getImageSampleIds({
        path: { collection_id: collectionId },
        body: { filters: filter },
        // A failed request must reach the error toast, not select no images.
        throwOnError: true
    });
    return data ?? [];
}
