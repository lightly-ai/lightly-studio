<script lang="ts">
    import { tick, untrack } from 'svelte';
    import { PUBLIC_VIDEOS_MEDIA_URL } from '$app/env/public';
    import {
        getAllFrames,
        type FrameView,
        type GetAllFramesResponse,
        type SampleView,
        type VideoFrameView,
        type VideoView
    } from '#lib/api/lightly_studio_local/index.ts';
    import SampleClassificationPills from '#lib/components/SampleClassificationPills/SampleClassificationPills.svelte';
    import SampleValueBadge from '#lib/components/SampleValueBadge/SampleValueBadge.svelte';
    import { hasValueBadge } from '#lib/components/SampleValueBadge/SampleValueBadge.helpers.ts';
    import { openVideoDetails } from '#lib/utils/openDetails/index.ts';
    import { isWholeVideoClassificationAnnotation } from '#lib/utils/index.ts';
    import VideoFrameAnnotationItem from '../VideoFrameAnnotationItem/VideoFrameAnnotationItem.svelte';
    import Video from '../Video/Video.svelte';
    import { isLargeTile } from './VideoItem.helpers';
    import { page } from '$app/state';

    let {
        video,
        size,
        showAnnotations = true,
        showCaption = false
    }: {
        video: VideoView;
        size: number;
        showAnnotations?: boolean;
        showCaption?: boolean;
    } = $props();

    let videoEl: HTMLVideoElement | null = $state(null);

    let currentFrame: FrameView | null = $state(null);

    let cursor = 0;
    let loading = false;
    let reachedEnd = false;
    const BATCH_SIZE = 50;
    let hoverTimer: ReturnType<typeof setTimeout> | null = null;
    const HOVER_DELAY = 200;
    let isHovering = false;
    // Start it with the initial frame
    let frames = $state<FrameView[]>(untrack(() => (video.frame == null ? [] : [video.frame])));

    // The preview clip is at most 480 px, so a large tile plays the original video to stay sharp.
    // Browsers cannot decode all originals, for example AVI files. Then the preview plays.
    let originalFailed = $state(false);
    const originalUrl = $derived(`${PUBLIC_VIDEOS_MEDIA_URL}/${video.sample_id}`);
    const videoSrc = $derived.by(() => {
        const devicePixelRatio = globalThis.window?.devicePixelRatio || 1;
        const playsOriginal = !originalFailed && isLargeTile({ size, devicePixelRatio });
        return playsOriginal ? originalUrl : `${originalUrl}/preview`;
    });

    // `Video` stops the old source when the source changes, for example when the grid size changes.
    let previousVideoSrc = untrack(() => videoSrc);
    $effect(() => {
        if (videoSrc === previousVideoSrc) return;
        previousVideoSrc = videoSrc;
        playNewSourceWhileHovering();
    });

    async function playNewSourceWhileHovering() {
        // Let `Video` set the new source first.
        await tick();
        if (isHovering) await playVideoWhenLoaded();
    }

    function handleVideoError() {
        if (videoSrc === originalUrl) originalFailed = true;
    }

    async function handleMouseEnter() {
        isHovering = true;
        hoverTimer = setTimeout(async () => {
            // Start both requests together: the video does not wait for the frames round trip.
            const framesLoaded = showAnnotations ? loadFrames() : Promise.resolve();
            await Promise.all([framesLoaded, playVideoWhenLoaded()]);
        }, HOVER_DELAY);
    }

    async function playVideoWhenLoaded() {
        if (!videoEl) return;
        // `handleMouseLeave` removes the source to free the connection.
        if (!videoEl.getAttribute('src')) {
            videoEl.src = videoSrc;
        }

        if (videoEl.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
            videoEl.load();
            await new Promise((res) =>
                videoEl?.addEventListener('loadeddata', res, { once: true })
            );
        }
        if (isHovering) videoEl?.play();
    }

    function handleMouseLeave() {
        isHovering = false;
        if (hoverTimer) {
            clearTimeout(hoverTimer);
            hoverTimer = null;
        }

        if (!videoEl) return;

        videoEl?.pause();
        videoEl.currentTime = 0;
        videoEl.removeAttribute('src');
        videoEl.load();
    }

    const datasetId = $derived(page.params.dataset_id!);

    function handleOnDoubleClick() {
        const collectionId = (video.sample as SampleView).collection_id;

        if (datasetId && collectionId) {
            openVideoDetails({
                datasetId,
                collectionType: 'video',
                collectionId,
                sampleId: video.sample_id
            });
        }
    }

    function onUpdate(frame: FrameView | VideoFrameView | null, index: number | null) {
        if (!showAnnotations) return;
        currentFrame = frame;
        if (index != null && cursor - index < BATCH_SIZE / 2 && index != 0) {
            loadFrames();
        }
    }

    async function loadFrames() {
        const collectionId = (video.frame?.sample as SampleView | undefined)?.collection_id;
        if (loading || reachedEnd || !collectionId) return;
        loading = true;
        try {
            appendFrames(await fetchFramePage(collectionId));
        } finally {
            loading = false;
        }
    }

    async function fetchFramePage(collectionId: string) {
        const { data: framePage } = await getAllFrames({
            path: { video_frame_collection_id: collectionId },
            query: { cursor, limit: BATCH_SIZE },
            body: { filter: { video_id: video.sample_id } }
        });
        return framePage;
    }

    function appendFrames(framePage: GetAllFramesResponse | undefined) {
        const newFrames = framePage?.data ?? [];
        if (newFrames.length === 0) {
            reachedEnd = true;
            return;
        }
        frames = [...frames, ...newFrames];
        cursor = framePage?.nextCursor ?? cursor + BATCH_SIZE;
    }

    const caption = $derived(
        showCaption && video.sample.captions?.length ? video.sample.captions[0] : null
    );

    const videoClassificationAnnotations = $derived(
        (video.sample.annotations ?? []).filter(isWholeVideoClassificationAnnotation)
    );
</script>

<div
    class="video-frame-container relative overflow-hidden rounded-lg"
    ondblclick={handleOnDoubleClick}
    role="img"
    style={`width: var(${video.width}); height: var(${video.height});`}
>
    <Video
        bind:videoEl
        {video}
        src={videoSrc}
        {frames}
        update={onUpdate}
        muted={true}
        playsinline={true}
        preload="none"
        {handleMouseEnter}
        {handleMouseLeave}
        onerror={handleVideoError}
        posterSize={size}
        className="h-full w-full cursor-pointer rounded-lg shadow-md"
    />
    {#if currentFrame}
        <VideoFrameAnnotationItem
            width={size}
            height={size}
            sampleWidth={currentFrame.width}
            sampleHeight={currentFrame.height}
            sample={currentFrame}
            showLabel={false}
        />
    {/if}
    <SampleClassificationPills
        sample={{ annotations: videoClassificationAnnotations }}
        hasBottomOverlay={Boolean(caption)}
        hasRightOverlay={hasValueBadge(video.order_value, video.similarity_score)}
        showAllSources
    />
    <SampleValueBadge
        orderValue={video.order_value}
        similarityScore={video.similarity_score}
        hasBottomOverlay={Boolean(caption)}
    />
    {#if caption}
        <div
            class="pointer-events-none absolute inset-x-0 bottom-0 z-10 rounded-b-lg bg-black/60 px-2 py-1 text-xs font-medium text-white"
        >
            <span class="block truncate" title={caption.text}>
                {caption.text}
            </span>
        </div>
    {/if}
</div>

<style>
    .video-frame-container {
        cursor: pointer;
        background-color: black;

        width: 100%;
        height: 100%;
    }

    :global(.sample-annotation *) {
        pointer-events: none;
    }
</style>
