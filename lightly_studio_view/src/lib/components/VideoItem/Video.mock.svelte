<script lang="ts">
    import type { FrameView } from '#lib/api/lightly_studio_local/index.ts';

    let {
        src,
        frames,
        handleMouseEnter,
        handleMouseLeave,
        onerror,
        videoEl = $bindable()
    }: {
        src: string;
        frames: FrameView[];
        handleMouseEnter: () => void;
        handleMouseLeave: () => void;
        onerror: () => void;
        videoEl: HTMLVideoElement | null;
    } = $props();
</script>

<video
    bind:this={videoEl}
    {src}
    muted
    data-testid="video"
    data-frame-count={frames.length}
    onmouseenter={handleMouseEnter}
    onmouseleave={handleMouseLeave}
    {onerror}
></video>
