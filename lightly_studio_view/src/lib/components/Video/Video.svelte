<script lang="ts">
    import { untrack } from 'svelte';
    import { PUBLIC_VIDEOS_FRAMES_MEDIA_URL, PUBLIC_VIDEOS_MEDIA_URL } from '$app/env/public';
    import type {
        FrameView,
        VideoFrameView,
        VideoView
    } from '#lib/api/lightly_studio_local/index.ts';
    import { getGridFrameURL, getGridThumbnailRequestSize } from '#lib/utils/index.ts';
    import { findFrame } from '#lib/utils/frame.ts';

    interface VideoProps {
        video: VideoView;
        src?: string;
        frames: FrameView[];
        update: (frame: FrameView | VideoFrameView | null, index: number | null) => void;
        videoEl: HTMLVideoElement | null;
        controls?: boolean;
        muted?: boolean;
        playsinline?: boolean;
        preload?: 'auto' | 'metadata' | 'none';
        className?: string;
        posterSize?: number;
        handleMouseEnter?: (event: MouseEvent) => void;
        handleMouseLeave?: (event: MouseEvent) => void;
        onplay?: () => void;
        onseeked?: (event: Event) => void;
        onerror?: () => void;
    }

    type VideoFrameCallback = Parameters<HTMLVideoElement['requestVideoFrameCallback']>[0];

    let {
        video,
        src,
        update,
        videoEl = $bindable(),
        frames = [],
        muted = true,
        playsinline = true,
        controls = false,
        preload = 'metadata',
        className = '',
        posterSize,
        handleMouseEnter = () => {},
        handleMouseLeave = () => {},
        onplay = () => {},
        onseeked = () => {},
        onerror = () => {}
    }: VideoProps = $props();

    let previousIndex: number | null = null;
    // The element is kept, because `videoEl` can already be null when the loop stops.
    let frameCallback: { el: HTMLVideoElement; id: number } | null = null;
    let previousVideoSrc: string | null = null;
    let sourceLoadError = $state<string | null>(null);
    // A refetch creates a new `video` object. Depend on the URL string only, so
    // the source is not reset while the sample stays the same.
    const videoSrc = $derived(src ?? `${PUBLIC_VIDEOS_MEDIA_URL}/${video.sample_id}`);

    // HTMLMediaElement.error.code values.
    const MEDIA_ERROR_MESSAGES: Record<number, string> = {
        1: 'Video loading was canceled.',
        2: 'Network error while loading the video.',
        3: 'Video decoding failed.',
        4: 'Video source is unavailable or unsupported.'
    };
    const posterUrl = $derived.by(() => {
        if (frames.length === 0) {
            return null;
        }

        if (!posterSize) {
            return `${PUBLIC_VIDEOS_FRAMES_MEDIA_URL}/${frames[0].sample_id}`;
        }

        const requestedSize = getGridThumbnailRequestSize(
            posterSize,
            globalThis.window?.devicePixelRatio || 1
        );
        // Always use high quality (JPEG) for grid posters to maintain performance.
        return getGridFrameURL({
            sampleId: frames[0].sample_id,
            quality: 'high',
            renderedWidth: requestedSize,
            renderedHeight: requestedSize
        });
    });

    function syncCurrentFrame() {
        if (!videoEl) return;
        syncFrameAt(videoEl.currentTime);
    }

    function syncFrameAt(timeS: number) {
        const { frame, index } = findFrame({ frames, currentTime: timeS });

        if (index !== null && previousIndex !== index) {
            // The sync effect depends on `frames` only, not on what `update` reads.
            untrack(() => update(frame, index));
            previousIndex = index;
        }
    }

    // The loop runs only during playback. A paused tile does no work per frame.
    function startFrameLoop() {
        clearFrameLoop();
        const el = videoEl;
        if (!el) return;

        // `mediaTime` is the time of the frame on screen. `currentTime` runs ahead between
        // the frames of a preview clip, which has fewer frames than the source.
        const onVideoFrame: VideoFrameCallback = (_now, { mediaTime }) => {
            syncFrameAt(mediaTime);
            frameCallback = { el, id: el.requestVideoFrameCallback(onVideoFrame) };
        };
        frameCallback = { el, id: el.requestVideoFrameCallback(onVideoFrame) };
    }

    function clearFrameLoop() {
        frameCallback?.el.cancelVideoFrameCallback(frameCallback.id);
        frameCallback = null;
    }

    // `load()` discards a queued `pause` event, so `emptied` must also stop the loop.
    function stopFrameLoop() {
        clearFrameLoop();
        syncCurrentFrame();
    }

    function handleVideoError() {
        clearFrameLoop();
        previousIndex = null;
        const errorCode = videoEl?.error?.code;
        sourceLoadError =
            (errorCode != null ? MEDIA_ERROR_MESSAGES[errorCode] : null) ??
            'Failed to load video source.';
        onerror();
    }

    function handleVideoLoadedData() {
        sourceLoadError = null;
    }

    function handleVideoPlay() {
        startFrameLoop();
        onplay();
    }

    function handleVideoSeeked(event: Event) {
        syncCurrentFrame();
        onseeked(event);
    }

    $effect(() => {
        if (!videoEl) return;

        const currentVideoSrc = videoSrc;

        if (previousVideoSrc !== null && previousVideoSrc !== currentVideoSrc) {
            previousIndex = null;
            videoEl.pause();
            videoEl.removeAttribute('src');
            videoEl.load();
        }

        sourceLoadError = null;
        videoEl.src = currentVideoSrc;
        previousVideoSrc = currentVideoSrc;

        return () => {
            clearFrameLoop();
        };
    });

    // Show the frame at the current time while the video is paused, for example
    // the first frame before the first play.
    $effect(() => {
        syncCurrentFrame();
    });

    // Release the streaming connection when the element goes away. Capture the
    // element, because `videoEl` can already be null during teardown.
    $effect(() => {
        const el = videoEl;
        if (!el) return;

        return () => {
            el.pause();
            el.removeAttribute('src');
            el.load();
        };
    });
</script>

<div class="relative h-full w-full">
    <video
        bind:this={videoEl}
        {muted}
        {playsinline}
        {preload}
        {controls}
        class={className}
        onmouseenter={handleMouseEnter}
        onmouseleave={handleMouseLeave}
        onplay={handleVideoPlay}
        onpause={stopFrameLoop}
        onended={stopFrameLoop}
        onseeked={handleVideoSeeked}
        onemptied={stopFrameLoop}
        onerror={handleVideoError}
        onloadeddata={handleVideoLoadedData}
        poster={posterUrl}
    ></video>
    {#if sourceLoadError}
        <div
            role="status"
            aria-live="polite"
            class="absolute inset-0 z-[10] flex items-center justify-center bg-black/70 p-2 text-center text-xs font-medium text-white"
        >
            {sourceLoadError}
        </div>
    {/if}
</div>
