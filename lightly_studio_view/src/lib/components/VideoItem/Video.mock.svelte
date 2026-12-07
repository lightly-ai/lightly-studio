<script lang="ts">
    import type { FrameView } from '$lib/api/lightly_studio_local';

    const { frames, handleMouseEnter }: { frames: FrameView[]; handleMouseEnter: () => void } =
        $props();
</script>

<div
    data-testid="video"
    data-frame-count={frames.length}
    role="img"
    onmouseenter={handleMouseEnter}
></div>
