import { getVideoSampleIds } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import type { VideoFilter } from '#lib/api/lightly_studio_local/types.gen.ts';

export async function fetchSampleIdsForVideos(
    collectionId: string,
    filter: VideoFilter | null
): Promise<string[]> {
    const { data } = await getVideoSampleIds({
        path: { collection_id: collectionId },
        body: { filter },
        // A failed request must reach the error toast, not select no videos.
        throwOnError: true
    });
    return data ?? [];
}
