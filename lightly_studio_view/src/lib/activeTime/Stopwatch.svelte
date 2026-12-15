<script lang="ts">
    import * as Popover from '$lib/components/ui/popover/index.js';
    import { Tooltip } from '$lib/components/ui/tooltip';
    import { formatDuration } from '$lib/utils/formatter/formatDuration';
    import Timer from '@lucide/svelte/icons/timer';
    import { TURN_COLORS } from '$lib/components/Workflow/workflowFileTexts';

    const { seconds }: { seconds: number } = $props();

    const time = $derived(formatDuration(seconds));
</script>

<Popover.Root>
    <Tooltip content={`Your time on this file: ${time}`} position="bottom" noTriggerRole>
        <Popover.Trigger
            data-testid="active-time-stopwatch"
            aria-label="Your time on this file"
            class="inline-flex size-6 items-center justify-center rounded-md hover:bg-accent"
            style="color: {TURN_COLORS.yours}"
        >
            <Timer class="size-4" aria-hidden="true" />
        </Popover.Trigger>
    </Tooltip>
    <Popover.Content class="w-auto p-3" data-testid="active-time-popover">
        <p class="text-xs text-muted-foreground">Your time on this file</p>
        <p class="text-2xl font-semibold tabular-nums" data-testid="active-time-value">{time}</p>
    </Popover.Content>
</Popover.Root>
