import { getVideoFrameSampleIds } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import type { VideoFrameFilter } from '#lib/api/lightly_studio_local/types.gen.ts';

export async function fetchSampleIdsForVideoFrames(
    collectionId: string,
    filter: VideoFrameFilter | null
): Promise<string[]> {
    const { data } = await getVideoFrameSampleIds({
        path: { video_frame_collection_id: collectionId },
        body: { filter },
        // A failed request must reach the error toast, not select no video frames.
        throwOnError: true
    });
    return data ?? [];
}
