<script lang="ts">
    import Paintbrush from '@lucide/svelte/icons/paintbrush';
    import RotateCcw from '@lucide/svelte/icons/rotate-ccw';
    import { Button } from '#lib/components/ui/button/index.ts';
    import { Popover, PopoverContent, PopoverTrigger } from '#lib/components/ui/popover/index.ts';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';
    import { AdjustmentSlider } from '#lib/components/DisplayAdjustmentsPopover/index.ts';
    import {
        DEFAULT_SOURCE_STYLE,
        MIN_SOURCE_OPACITY,
        useSourceStyles,
        type SourceLineStyle
    } from '#lib/components/PointCloudLabelingWorkspace/useSourceStyles/index.ts';

    interface Props {
        /** The annotation source whose style the button edits. */
        sourceName: string;
    }

    let { sourceName }: Props = $props();

    const { sourceStylesStore, setSourceStyle, resetSourceStyle } = useSourceStyles();
    const LINE_STYLE_OPTIONS: { value: SourceLineStyle; label: string }[] = [
        { value: 'solid', label: 'Solid' },
        { value: 'dashed', label: 'Dashed' }
    ];

    const hasSavedStyle = $derived(Object.hasOwn($sourceStylesStore, sourceName));
    const style = $derived(hasSavedStyle ? $sourceStylesStore[sourceName] : DEFAULT_SOURCE_STYLE);
</script>

<Popover>
    <Tooltip content="Source style" noTriggerRole>
        <PopoverTrigger>
            {#snippet child({ props })}
                <Button
                    {...props}
                    variant="ghost"
                    size="icon"
                    class="h-7 w-7 shrink-0 text-muted-foreground"
                    aria-label="Source style"
                >
                    <Paintbrush class="size-4 shrink-0" />
                </Button>
            {/snippet}
        </PopoverTrigger>
    </Tooltip>
    <PopoverContent side="left" class="w-60">
        <div class="flex items-center justify-between">
            <span class="text-sm font-medium">Source style</span>
            <Button
                variant="ghost"
                size="icon"
                class="h-7 w-7"
                aria-label="Reset source style"
                disabled={!hasSavedStyle}
                onclick={() => resetSourceStyle(sourceName)}
            >
                <RotateCcw class="size-4" />
            </Button>
        </div>
        <div class="mt-3 flex flex-col gap-3">
            <div class="flex gap-1">
                {#each LINE_STYLE_OPTIONS as option (option.value)}
                    <Button
                        variant={style.lineStyle === option.value ? 'secondary' : 'ghost'}
                        size="sm"
                        class="flex-1"
                        aria-pressed={style.lineStyle === option.value}
                        onclick={() =>
                            setSourceStyle(sourceName, { ...style, lineStyle: option.value })}
                    >
                        {option.label}
                    </Button>
                {/each}
            </div>
            <AdjustmentSlider
                label="Opacity"
                min={MIN_SOURCE_OPACITY}
                max={1}
                bind:value={
                    () => style.opacity,
                    (opacity) => setSourceStyle(sourceName, { ...style, opacity })
                }
            />
        </div>
    </PopoverContent>
</Popover>
