<script lang="ts">
    import type { Snippet } from 'svelte';
    import { Button } from '#lib/components/ui/button/index.ts';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';

    interface Props {
        /** The accessible name of the button. */
        label: string;
        tooltip: string;
        onclick: (event: MouseEvent) => void;
        /** The icon. */
        children: Snippet;
    }

    const { label, tooltip, onclick, children }: Props = $props();
    const descriptionId = $props.id();
</script>

<Tooltip content={tooltip} noTriggerRole triggerClass="flex">
    <!-- The tooltip describes its wrapper, which cannot get focus, so the button needs its own description. -->
    <span id={descriptionId} hidden>{tooltip}</span>
    <Button
        variant="ghost"
        size="icon"
        class="size-auto rounded-sm hover:bg-transparent"
        aria-label={label}
        aria-describedby={descriptionId}
        onclick={(event: MouseEvent) => {
            event.stopPropagation();
            onclick(event);
        }}
    >
        {@render children()}
    </Button>
</Tooltip>
