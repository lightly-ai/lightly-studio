<script lang="ts">
    /**
     * Mute button with a volume slider in the style of the seek bar.
     */
    import Volume1 from '@lucide/svelte/icons/volume-1';
    import Volume2 from '@lucide/svelte/icons/volume-2';
    import VolumeX from '@lucide/svelte/icons/volume-x';
    import { Slider } from '#lib/components/ui/slider/index.ts';

    interface VolumeControlProps {
        /** Volume from 0 to 1. */
        volume: number;
        isMuted: boolean;
        onVolumeChange: (volume: number) => void;
        onToggleMute: () => void;
        /** Classes of the mute button, so that it matches the other buttons of the bar. */
        buttonClass: string;
    }

    const { volume, isMuted, onVolumeChange, onToggleMute, buttonClass }: VolumeControlProps =
        $props();

    const VOLUME_STEP = 0.05;
    const LOW_VOLUME = 0.5;

    const isSilent = $derived(isMuted || volume === 0);
    // The slider shows 0 while muted, so that it agrees with the icon.
    const sliderValue = $derived(isSilent ? 0 : volume);
</script>

<div class="flex items-center gap-1">
    <button
        type="button"
        class={buttonClass}
        aria-label={isSilent ? 'Unmute' : 'Mute'}
        onclick={onToggleMute}
    >
        {#if isSilent}
            <VolumeX class="size-4" />
        {:else if volume < LOW_VOLUME}
            <Volume1 class="size-4" />
        {:else}
            <Volume2 class="size-4" />
        {/if}
    </button>
    <div class="volume-slider w-16">
        <Slider
            type="single"
            class="h-3 cursor-pointer"
            value={sliderValue}
            min={0}
            max={1}
            step={VOLUME_STEP}
            thumbPositioning="exact"
            thumbLabel="Volume"
            onValueChange={onVolumeChange}
        />
    </div>
</div>

<style>
    /* Same track, fill, and thumb as the seek bar. */
    .volume-slider :global(span[data-orientation]:not([data-slider-range])) {
        height: 4px;
        background-color: rgb(255 255 255 / 0.25);
    }

    .volume-slider :global([data-slider-thumb]) {
        width: 12px;
        height: 12px;
        border: none;
        background-color: hsl(var(--primary));
        opacity: 0;
        transition: opacity 150ms;
    }

    .volume-slider:hover :global([data-slider-thumb]),
    .volume-slider :global([data-slider-thumb]:focus-visible) {
        opacity: 1;
    }
</style>
