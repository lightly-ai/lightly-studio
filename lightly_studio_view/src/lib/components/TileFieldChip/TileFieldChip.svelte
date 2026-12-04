<script lang="ts">
    import TileFieldMarker from '$lib/components/TileFieldMarker/TileFieldMarker.svelte';
    import { cn } from '$lib/utils';
    import type { TileChip } from '$lib/components/TileFieldChips/getTileChips';

    interface Props {
        chip: TileChip;
        /** `small` on narrow tiles: 10px text instead of 12px. */
        size?: 'small' | 'default';
    }

    const { chip, size = 'default' }: Props = $props();
</script>

<!-- Classes are filled with their color; tags are outlined, with a dot in their color. -->
<span
    class={cn(
        'box-border flex min-w-0 max-w-full shrink-0 items-center overflow-hidden text-white backdrop-blur-sm',
        size === 'small'
            ? 'h-4 gap-0.5 px-1 text-[10px] leading-4'
            : 'h-5 gap-1 px-1.5 text-xs leading-5',
        chip.kind === 'class' ? 'rounded font-medium' : 'bg-black/60',
        chip.kind === 'tag' && 'rounded-full border-[1.5px] border-solid font-medium',
        chip.kind === 'source' && 'rounded border border-solid font-medium',
        chip.kind === 'metadata' && 'rounded font-normal'
    )}
    data-testid="tile-field-chip"
    data-kind={chip.kind}
    style:background-color={chip.kind === 'class' ? chip.color : undefined}
    style:color={chip.textColor}
    style:border-color={chip.kind === 'source' || chip.kind === 'tag' ? chip.color : undefined}
>
    {#if chip.kind === 'tag'}
        <span
            class="inline-block size-1.5 shrink-0 rounded-full"
            style:background-color={chip.color}
            aria-hidden="true"
        ></span>
    {:else if chip.kind === 'source'}
        <TileFieldMarker kind={chip.kind} />
    {/if}
    <!-- A narrow chip cuts the label first, so the value stays readable, then the value. -->
    {#if chip.label}
        <span class="min-w-0 shrink-[100] truncate font-normal text-white/70">{chip.label}</span>
    {/if}
    <span class="min-w-[2ch] truncate">{chip.text}</span>
</span>
