<script lang="ts">
    /**
     * Video player on Video.js with our copy of its default skin: auto-hiding controls, a
     * settings menu with playback speed, picture-in-picture, full screen, and YouTube keyboard
     * keys. The Video.js elements load on first use.
     *
     * The app keeps its own `<video>` element, so frame sync and overlays read it directly.
     * The editable event timeline sits below the player, because the control bar hides
     * during playback.
     *
     * @example
     * ```svelte
     * <VideoPlayer src="video.mp4" />
     * ```
     */
    import type { Snippet } from 'svelte';
    import type { HTMLVideoAttributes } from 'svelte/elements';
    import { cn } from '$lib/utils/shadcn.js';
    import { MEDIA_ERROR_MESSAGES } from './errors';
    import VideoEventTimeline from '../VideoEventTimeline/VideoEventTimeline.svelte';
    import VideoPlayerSkin from './VideoPlayerSkin/VideoPlayerSkin.svelte';
    import { loadVideoPlayerElements } from './loadVideoPlayerElements';
    import { useVideoPlayback } from './useVideoPlayback.svelte';
    import type { VideoEvent } from '$lib/utils';

    interface VideoPlayerProps {
        /** Video source URL. */
        src: string;

        /**
         * Bindable reference to the video element. It is `null` until the player has loaded.
         * @bindable
         */
        videoEl?: HTMLVideoElement | null;

        /**
         * Additional HTML video element attributes.
         * Default: { muted: true, playsinline: true, preload: 'metadata' }
         */
        videoProps?: HTMLVideoAttributes;

        /**
         * Start position in seconds for the current `src`; `null` waits (e.g.
         * until a frame deep-link timestamp is known).
         * @default 0
         */
        startTimeS?: number | null;

        /** Time-bounded events rendered as a clickable bar below the player. */
        events?: VideoEvent[];

        /**
         * Total video duration in seconds, used to position the event bars. Falls back to the
         * element's own duration once metadata loads.
         */
        durationS?: number;

        /** Allow dragging event edges on the event bar to edit their time span. */
        editableEvents?: boolean;

        /** Called with the new span when an event edge finishes being edited. */
        onEventResize?: (event: VideoEvent, startTimeS: number, endTimeS: number) => void;

        /** Called with a default span when the user adds a new event. */
        onEventAdd?: (startTimeS: number, endTimeS: number) => void;

        /** Called when the user deletes an event. */
        onEventDelete?: (event: VideoEvent) => void;

        /**
         * Content drawn over the video box, such as annotations. It stays visible in full
         * screen and does not take pointer events.
         */
        overlay?: Snippet;
    }

    let {
        src,
        videoEl = $bindable(null),
        videoProps = {},
        startTimeS = 0,
        events = [],
        durationS,
        editableEvents = false,
        onEventResize,
        onEventAdd,
        onEventDelete,
        overlay
    }: VideoPlayerProps = $props();

    const PLAYBACK_RATES = '0.25 0.5 0.75 1 1.25 1.5 2';

    const defaultVideoProps: HTMLVideoAttributes = {
        muted: true,
        playsinline: true,
        preload: 'metadata'
    };

    // `class`, `onerror`, and `onloadeddata` are applied separately: `class` to merge it, and
    // the handlers to chain consumer callbacks with the built-in error state.
    const mergedVideoProps = $derived.by(() => {
        const restVideoProps = { ...videoProps };
        delete restVideoProps.class;
        delete restVideoProps.onerror;
        delete restVideoProps.onloadeddata;
        return {
            ...defaultVideoProps,
            ...restVideoProps,
            // The skin draws the controls.
            controls: false
        };
    });
    const videoClass = $derived(videoProps.class);

    let sourceLoadError = $state<string | null>(null);

    const playback = useVideoPlayback({
        getVideoEl: () => videoEl,
        getSrc: () => src,
        getStartTimeS: () => startTimeS
    });

    const effectiveDurationS = $derived(durationS ?? playback.durationS);
    const showEvents = $derived(events.length > 0 || editableEvents);

    function handleVideoError() {
        const errorCode = videoEl?.error?.code;
        sourceLoadError = errorCode
            ? MEDIA_ERROR_MESSAGES[errorCode]
            : 'Failed to load video source.';
    }
</script>

<div class="flex h-full min-h-0 w-full flex-col overflow-hidden bg-black">
    <div class="relative min-h-0 w-full flex-1">
        {#await loadVideoPlayerElements() then}
            <video-player default-playback-rates={PLAYBACK_RATES}>
                <VideoPlayerSkin>
                    <video
                        bind:this={videoEl}
                        class={cn('h-full w-full', videoClass)}
                        {src}
                        {...mergedVideoProps}
                        onerror={(e) => {
                            handleVideoError();
                            videoProps.onerror?.(e);
                        }}
                        onloadeddata={(e) => {
                            sourceLoadError = null;
                            videoProps.onloadeddata?.(e);
                        }}
                    ></video>
                    {#if overlay}
                        <div class="pointer-events-none absolute inset-0">
                            {@render overlay()}
                        </div>
                    {/if}
                    {#if sourceLoadError}
                        <div
                            role="status"
                            aria-live="polite"
                            class="absolute inset-0 z-[10] flex items-center justify-center bg-black/70 p-2 text-center text-xs font-medium text-white"
                        >
                            {sourceLoadError}
                        </div>
                    {/if}
                </VideoPlayerSkin>
            </video-player>
        {:catch}
            <div
                role="alert"
                class="flex h-full items-center justify-center p-2 text-center text-xs font-medium text-white"
            >
                Failed to load the video player. Reload the page to try again.
            </div>
        {/await}
    </div>
    {#if showEvents}
        <VideoEventTimeline
            class="w-full shrink-0 px-3 py-2"
            {events}
            durationS={effectiveDurationS}
            currentTimeS={playback.currentTimeS}
            onSeek={playback.seekTo}
            editable={editableEvents}
            onResize={onEventResize}
            onAddEvent={onEventAdd}
            onDelete={onEventDelete}
            showHeader={false}
        />
    {/if}
</div>
