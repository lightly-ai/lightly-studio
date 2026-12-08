<script lang="ts">
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import PanelBottom from '@lucide/svelte/icons/panel-bottom';
    import { Badge } from '$lib/components/ui/badge';

    interface Props {
        compact: boolean;
        shownCount: number;
    }

    const { compact, shownCount }: Props = $props();
</script>

<PanelBottom class="size-4" />
{#if !compact}
    Show
{/if}
<!-- The trigger's aria-label gives the count, so the badge is hidden. -->
<Badge variant="secondary" class="px-1.5 py-0" aria-hidden="true" data-testid="tile-fields-count">
    {shownCount}
</Badge>
<ChevronDown class="size-4 opacity-50" />
