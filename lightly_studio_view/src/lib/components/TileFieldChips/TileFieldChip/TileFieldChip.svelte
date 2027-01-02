<script lang="ts">
    import { TileFieldMarker } from '#lib/components/TileFieldMarker/index.ts';
    import type { TileChip } from '../getTileChips';
    import { cn } from '#lib/utils/index.ts';

    type ChipSize = 'small' | 'default';
    /** `more` is the +N chip that stands for the chips that do not fit. */
    type ChipKind = TileChip['kind'] | 'more';

    interface Props {
        chip: Pick<TileChip, 'label' | 'text' | 'color' | 'textColor'> & { kind: ChipKind };
        /** `small` on narrow tiles: 10px text instead of 12px. */
        size?: ChipSize;
    }

    const { chip, size = 'default' }: Props = $props();

    const SIZE_CLASSES: Record<ChipSize, string> = {
        small: 'h-4 gap-0.5 px-1 text-[10px] leading-4',
        default: 'h-5 gap-1 px-1.5 text-xs leading-5'
    };
    const KIND_CLASSES: Record<ChipKind, string> = {
        class: 'rounded font-medium',
        tag: 'rounded-full border-[1.5px] border-solid bg-black/60 font-medium',
        source: 'rounded border border-solid bg-black/60 font-medium',
        metadata: 'rounded border border-solid border-white/25 bg-black/60 font-normal',
        more: 'rounded border border-solid border-border bg-secondary font-medium text-secondary-foreground'
    };
</script>

<span
    class={cn(
        'box-border flex min-w-0 max-w-full shrink-0 items-center overflow-hidden text-white backdrop-blur-sm',
        SIZE_CLASSES[size],
        KIND_CLASSES[chip.kind]
    )}
    data-testid="tile-field-chip"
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
        <span class="min-w-0 shrink-[100] truncate font-normal opacity-70">{chip.label}</span>
    {/if}
    <span class="min-w-[2ch] truncate">{chip.text}</span>
</span>
