<script lang="ts">
    import type { Snippet } from 'svelte';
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
</script>

<Tooltip content={tooltip} noTriggerRole triggerClass="flex">
    <button
        type="button"
        aria-label={label}
        class="flex items-center"
        onclick={(event) => {
            event.stopPropagation();
            onclick(event);
        }}
    >
        {@render children()}
    </button>
</Tooltip>
