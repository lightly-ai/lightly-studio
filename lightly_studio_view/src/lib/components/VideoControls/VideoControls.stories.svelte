<script module>
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import VideoControls from './VideoControls.svelte';

    const { Story } = defineMeta({
        title: 'Components/VideoControls',
        component: VideoControls,
        tags: ['autodocs']
    });
    // The bar owns no state; the Playground wires local state so the scrubber
    // and transport buttons actually respond.
    let currentTimeS = $state(15);
    let durationS = $state(120);
    let isPlaying = $state(false);
    let isMuted = $state(true);
    let volume = $state(1);
    let isFullscreen = $state(false);
    let playbackRate = $state(1);

    // Two disjoint spans, like after a seek ahead past the loaded data.
    const bufferedRanges = [
        { startS: 0, endS: 40 },
        { startS: 60, endS: 75 }
    ];

    // Separate state for the short-clip story so its arrow-key stepping is
    // independent of the Playground.
    let shortCurrentTimeS = $state(0);
</script>

<!-- Rendered on a dark backdrop since the bar is designed to overlay a video. -->
<Story name="Playground" asChild>
    <div class="w-[640px] max-w-full bg-black">
        <VideoControls
            {currentTimeS}
            {durationS}
            {isPlaying}
            {volume}
            {isMuted}
            {isFullscreen}
            {playbackRate}
            {bufferedRanges}
            onPlayPause={() => (isPlaying = !isPlaying)}
            onSeek={(timeS) => (currentTimeS = timeS)}
            onVolumeChange={(nextVolume) => {
                volume = nextVolume;
                isMuted = nextVolume === 0;
            }}
            onToggleMute={() => {
                // Same as the player: unmuting at volume 0 restores half volume.
                const isSilent = isMuted || volume === 0;
                if (volume === 0) volume = 0.5;
                isMuted = !isSilent;
            }}
            onToggleFullscreen={() => (isFullscreen = !isFullscreen)}
            onPlaybackRateChange={(rate) => (playbackRate = rate)}
        />
    </div>
</Story>

<Story name="Paused" asChild>
    <div class="w-[640px] max-w-full bg-black">
        <VideoControls
            currentTimeS={15}
            durationS={120}
            isPlaying={false}
            volume={1}
            isMuted={true}
            isFullscreen={false}
            playbackRate={1}
            {bufferedRanges}
            onPlayPause={() => {}}
            onSeek={() => {}}
            onVolumeChange={() => {}}
            onToggleMute={() => {}}
            onToggleFullscreen={() => {}}
            onPlaybackRateChange={() => {}}
        />
    </div>
</Story>

<!--
    Focus the scrubber and press the arrow keys: the step is capped to a
    fraction of the duration so a short clip steps in ~1s increments instead of
    leaping straight to the end.
-->
<Story name="Short clip" asChild>
    <div class="w-[640px] max-w-full bg-black">
        <VideoControls
            currentTimeS={shortCurrentTimeS}
            durationS={4}
            isPlaying={false}
            volume={1}
            isMuted={true}
            isFullscreen={false}
            playbackRate={1}
            onPlayPause={() => {}}
            onSeek={(timeS) => (shortCurrentTimeS = timeS)}
            onVolumeChange={() => {}}
            onToggleMute={() => {}}
            onToggleFullscreen={() => {}}
            onPlaybackRateChange={() => {}}
        />
    </div>
</Story>

<Story name="Playing near end" asChild>
    <div class="w-[640px] max-w-full bg-black">
        <VideoControls
            currentTimeS={118}
            durationS={120}
            isPlaying={true}
            volume={1}
            isMuted={false}
            isFullscreen={true}
            playbackRate={1}
            onPlayPause={() => {}}
            onSeek={() => {}}
            onVolumeChange={() => {}}
            onToggleMute={() => {}}
            onToggleFullscreen={() => {}}
            onPlaybackRateChange={() => {}}
        />
    </div>
</Story>
