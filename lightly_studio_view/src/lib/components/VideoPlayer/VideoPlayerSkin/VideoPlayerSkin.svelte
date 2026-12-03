<script lang="ts">
    /**
     * Light-DOM copy of the Video.js v10.7.1 default video skin (Apache License 2.0).
     *
     * Changes to the original: no poster, title, error dialog, captions, quality, audio,
     * Cast, or AirPlay controls, because local datasets do not use them. Speed labels read
     * "Normal" for 1. The elements and styles come from `loadVideoPlayerElements`, which
     * must resolve before this component renders.
     */
    import type { Snippet } from 'svelte';
    import VideoPlayerControls from './VideoPlayerControls/VideoPlayerControls.svelte';
    import VideoPlayerHotkeys from './VideoPlayerHotkeys/VideoPlayerHotkeys.svelte';
    import VideoPlayerIndicators from './VideoPlayerIndicators/VideoPlayerIndicators.svelte';

    interface VideoPlayerSkinProps {
        /** The `<video>` element and any content drawn over it. */
        children: Snippet;
    }

    const { children }: VideoPlayerSkinProps = $props();
</script>

<media-container
    class="media-skin media-container video-skin relative block h-full w-full"
    data-theme="default"
    data-preset="video"
    style="--media-accent-color: hsl(var(--primary));"
>
    {@render children()}
    <media-buffering-indicator class="media-buffering-indicator">
        <media-icon name="spinner" class="media-buffering-indicator-spinner-icon"></media-icon>
    </media-buffering-indicator>
    <VideoPlayerControls />
    <VideoPlayerHotkeys />
    <VideoPlayerIndicators />
</media-container>
