<script lang="ts">
    import type { Snippet } from 'svelte';
    import { capturedProps } from './VideoDetailsStub.test.svelte';

    // Stands in for VideoPlayer: binds a real <video> and draws the overlay snippet.
    let {
        videoEl = $bindable(null),
        overlay,
        ...rest
    }: { videoEl?: HTMLVideoElement | null; overlay?: Snippet; [key: string]: unknown } = $props();

    $effect(() => {
        capturedProps.push({ ...rest });
    });
</script>

<video bind:this={videoEl}></video>
{@render overlay?.()}
