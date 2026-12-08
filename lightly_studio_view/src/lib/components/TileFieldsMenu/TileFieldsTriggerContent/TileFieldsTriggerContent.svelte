<script lang="ts">
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import PanelBottom from '@lucide/svelte/icons/panel-bottom';
    import { Badge } from '$lib/components/ui/badge';

    interface Props {
        compact: boolean;
        isChanged: boolean;
        shownCount: number;
    }

    const { compact, isChanged, shownCount }: Props = $props();
</script>

<PanelBottom class="size-4" />
{#if !compact}
    Show
{/if}
<!-- The trigger's aria-label gives the count, so the dot and the badge are hidden. -->
{#if isChanged && compact}
    <span
        class="size-1.5 rounded-full bg-primary"
        aria-hidden="true"
        data-testid="tile-fields-changed-dot"
    ></span>
{:else if isChanged}
    <Badge
        variant="secondary"
        class="px-1.5 py-0"
        aria-hidden="true"
        data-testid="tile-fields-count"
    >
        {shownCount}
    </Badge>
{/if}
<ChevronDown class="size-4 opacity-50" />
