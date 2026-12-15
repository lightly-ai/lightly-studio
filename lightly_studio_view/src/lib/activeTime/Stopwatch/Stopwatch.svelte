<script lang="ts">
    import * as Popover from '$lib/components/ui/popover/index.js';
    import { Tooltip } from '$lib/components/ui/tooltip';
    import { formatDuration } from '$lib/utils';
    import Timer from '@lucide/svelte/icons/timer';

    interface Props {
        seconds: number;
        counting: boolean;
    }

    const { seconds, counting }: Props = $props();

    const LABEL = 'Your time on this file';
    const time = $derived(formatDuration(seconds));
</script>

<Popover.Root>
    <Tooltip content={`${LABEL}: ${time}`} position="bottom" noTriggerRole>
        <Popover.Trigger
            data-testid="active-time-stopwatch"
            data-counting={counting}
            aria-label={LABEL}
            class="inline-flex size-6 items-center justify-center rounded-md hover:bg-accent {counting
                ? 'text-[#3bd99f]'
                : 'text-muted-foreground'}"
        >
            <Timer class="size-4" aria-hidden="true" />
        </Popover.Trigger>
    </Tooltip>
    <Popover.Content class="w-auto p-3" data-testid="active-time-popover">
        <p class="text-xs text-muted-foreground">{LABEL}</p>
        <p class="text-2xl font-semibold tabular-nums" data-testid="active-time-value">{time}</p>
    </Popover.Content>
</Popover.Root>
