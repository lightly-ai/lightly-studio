<script lang="ts">
    import { useVideoPlayback } from './useVideoPlayback.svelte';

    interface Props {
        videoEl: HTMLVideoElement | null;
        src: string;
        startTimeS: number | null;
        onReady: (result: ReturnType<typeof useVideoPlayback>) => void;
    }

    const { videoEl, src, startTimeS, onReady }: Props = $props();

    const playback = useVideoPlayback({
        getVideoEl: () => videoEl,
        getSrc: () => src,
        getStartTimeS: () => startTimeS
    });

    $effect(() => {
        onReady(playback);
    });
</script>
