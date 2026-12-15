<script lang="ts">
    import * as Popover from '$lib/components/ui/popover/index.js';
    import { Tooltip } from '$lib/components/ui/tooltip';
    import { Button } from '$lib/components/ui/button';
    import { cn, formatDuration } from '$lib/utils';
    import Pause from '@lucide/svelte/icons/pause';
    import Play from '@lucide/svelte/icons/play';
    import Timer from '@lucide/svelte/icons/timer';

    interface Props {
        seconds: number;
        counting: boolean;
        paused: boolean;
        onPause: () => void;
        onResume: () => void;
    }

    const { seconds, counting, paused, onPause, onResume }: Props = $props();

    const LABEL = 'Your time on this file';
    const time = $derived(formatDuration(seconds));
</script>

<Popover.Root>
    <Tooltip content={`${LABEL}: ${time}`} position="bottom" noTriggerRole>
        <Popover.Trigger
            data-testid="active-time-stopwatch"
            data-counting={counting}
            data-paused={paused}
            aria-label={LABEL}
            class={cn(
                'relative inline-flex size-6 items-center justify-center rounded-md hover:bg-accent',
                counting ? 'text-[#3bd99f]' : 'text-muted-foreground'
            )}
        >
            <Timer class="size-4" aria-hidden="true" />
            {#if paused}
                <span
                    data-testid="active-time-paused-mark"
                    class="absolute bottom-0 right-0 flex size-2.5 items-center justify-center rounded-full bg-background"
                    aria-hidden="true"
                >
                    <Pause class="size-2 text-[#f59e0b]" />
                </span>
            {/if}
        </Popover.Trigger>
    </Tooltip>
    <Popover.Content class="w-auto p-3" data-testid="active-time-popover">
        <p class="text-xs text-muted-foreground">{LABEL}</p>
        <div class="flex items-center gap-4">
            <p
                class={cn('text-2xl font-semibold tabular-nums', paused && 'text-muted-foreground')}
                data-testid="active-time-value"
                data-paused={paused}
            >
                {time}
            </p>
            <Button variant="outline" size="sm" onclick={paused ? onResume : onPause}>
                {#if paused}
                    <Play class="size-3.5" aria-hidden="true" />Resume
                {:else}
                    <Pause class="size-3.5" aria-hidden="true" />Pause
                {/if}
            </Button>
        </div>
    </Popover.Content>
</Popover.Root>
