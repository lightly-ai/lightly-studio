<script lang="ts">
    import type { FrameView } from '$lib/api/lightly_studio_local';

    let {
        frames,
        handleMouseEnter,
        videoEl = $bindable()
    }: {
        frames: FrameView[];
        handleMouseEnter: () => void;
        videoEl: HTMLVideoElement | null;
    } = $props();
</script>

<video
    bind:this={videoEl}
    data-testid="video"
    data-frame-count={frames.length}
    onmouseenter={handleMouseEnter}
></video>
