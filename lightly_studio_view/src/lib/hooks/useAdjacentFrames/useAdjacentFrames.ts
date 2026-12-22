import { SampleType, type VideoFrameAdjacentFilter } from '#lib/api/lightly_studio_local/index.ts';
import { get } from 'svelte/store';
import { useAdjacentSamples } from '../useAdjacentSamples/useAdjacentSamples';
import { useFramesFilter } from '../useFramesFilter/useFramesFilter';
import { useVideoFilters } from '../useVideoFilters/useVideoFilters';
import { useGlobalStorage } from '../useGlobalStorage';

type FrameAdjacentFilters = { filter_type: 'video_frame_adjacent' } & VideoFrameAdjacentFilter;

export const useAdjacentFrames = (
    getParams: () => { sampleId: string; collectionId: string; fromVideos?: boolean }
) => {
    const { videoFilter, filterParams: videoFilterParams } = useVideoFilters();
    const { textEmbedding } = useGlobalStorage();
    const { frameFilter } = useFramesFilter();

    const getVideoOrderFilters = (collectionId: string) => {
        const videoFilterValue = get(videoFilter);
        const videoCollectionId = get(videoFilterParams)?.collection_id;

        return {
            filter_type: 'video_frame_adjacent',
            video_frame_filter: { collection_id: collectionId, filter: { frame_number: {} } },
            video_filter:
                videoFilterValue && videoCollectionId
                    ? { collection_id: videoCollectionId, filter: videoFilterValue }
                    : undefined,
            video_text_embedding: get(textEmbedding)?.embedding
        } as FrameAdjacentFilters;
    };

    const getFrameOrderFilters = (collectionId: string) =>
        ({
            filter_type: 'video_frame_adjacent',
            video_frame_filter: {
                collection_id: collectionId,
                filter: get(frameFilter) ?? { frame_number: {} }
            }
        }) as FrameAdjacentFilters;

    return useAdjacentSamples(() => {
        const { sampleId, collectionId, fromVideos = false } = getParams();
        return {
            sampleId,
            body: {
                sample_type: SampleType.VIDEO_FRAME,
                collection_id: collectionId,
                filters: fromVideos
                    ? getVideoOrderFilters(collectionId)
                    : getFrameOrderFilters(collectionId)
            }
        };
    });
};
