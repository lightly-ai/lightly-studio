<script lang="ts">
    import { goto } from '$app/navigation';
    import type { SampleView, VideoFrameView } from '#lib/api/lightly_studio_local/index.ts';
    import { routeHelpers } from '#lib/routes.ts';
    import { getGridFrameURL, getGridThumbnailRequestSize } from '#lib/utils/index.ts';
    import VideoFrameAnnotationItem from '../VideoFrameAnnotationItem/VideoFrameAnnotationItem.svelte';
    import { page } from '$app/state';

    let { videoFrame, size }: { videoFrame: VideoFrameView; size: number } = $props();

    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type!);

    function handleOnDoubleClick() {
        const collectionId = (videoFrame.sample as SampleView).collection_id;
        if (datasetId && collectionType && collectionId) {
            goto(
                routeHelpers.toFramesDetails(
                    datasetId,
                    collectionType,
                    collectionId,
                    videoFrame.sample_id
                )
            );
        }
    }

    const frameUrl = $derived.by(() => {
        const requestedSize = getGridThumbnailRequestSize(
            size,
            globalThis.window?.devicePixelRatio || 1
        );
        return getGridFrameURL({
            sampleId: videoFrame.sample_id,
            quality: 'high',
            renderedWidth: requestedSize,
            renderedHeight: requestedSize
        });
    });
</script>

<div
    class="video-frame-container relative overflow-hidden rounded-lg"
    ondblclick={handleOnDoubleClick}
    role="img"
    style={`width: var(${videoFrame.video.width}); height: var(${videoFrame.video.height});`}
>
    <img
        src={frameUrl}
        alt={`${videoFrame.sample_id}-${videoFrame.frame_number}`}
        draggable="false"
    />
    <VideoFrameAnnotationItem
        width={size}
        height={size}
        sampleWidth={videoFrame.width}
        sampleHeight={videoFrame.height}
        sample={videoFrame}
    />
</div>

<style>
    img {
        width: 100%;
        height: 100%;
        object-fit: contain;
    }

    .video-frame-container {
        cursor: pointer;
        background-color: black;

        width: 100%;
        height: 100%;
    }
</style>
