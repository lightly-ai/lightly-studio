<script lang="ts">
    /** Playback speed dropdown for the video control bar. */
    import { Select, type SelectItem } from '$lib/components/Select';

    interface PlaybackRateSelectProps {
        /** Current playback rate, where 1 is normal speed. */
        playbackRate: number;
        onPlaybackRateChange: (rate: number) => void;
    }

    const { playbackRate, onPlaybackRateChange }: PlaybackRateSelectProps = $props();

    const PLAYBACK_RATES = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2];
    const playbackRateItems: SelectItem[] = PLAYBACK_RATES.map((rate) => ({
        value: String(rate),
        label: `${rate}×`
    }));
</script>

<!-- The bar overlays a video, so the trigger needs white text instead of the theme foreground. -->
<Select
    items={playbackRateItems}
    value={String(playbackRate)}
    size="xs"
    variant="ghost"
    class="h-5 w-auto gap-1 px-1 text-white hover:bg-white/10 hover:text-white/80"
    testId="video-playback-rate-select"
    selectProps={{ 'aria-label': 'Playback speed' }}
    onValueChange={(rate) => onPlaybackRateChange(Number(rate))}
/>
