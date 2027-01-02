<script lang="ts">
    import ChevronDown from '@lucide/svelte/icons/chevron-down';
    import PanelBottom from '@lucide/svelte/icons/panel-bottom';
    import { Button } from '#lib/components/index.ts';
    import { Badge } from '#lib/components/ui/badge/index.ts';

    interface Props {
        /** The props the popover gives its trigger. */
        triggerProps: Record<string, unknown>;
        compact: boolean;
        shownCount: number;
    }

    const { triggerProps, compact, shownCount }: Props = $props();

    const label = $derived(
        `Show on thumbnails, ${shownCount} ${shownCount === 1 ? 'field' : 'fields'} shown`
    );
</script>

<Button
    variant="ghost"
    icon={PanelBottom}
    iconAfter={ChevronDown}
    iconAfterClass="opacity-50"
    ariaLabel={label}
    buttonProps={{
        ...triggerProps,
        size: 'sm',
        class: 'text-diffuse-foreground hover:text-foreground',
        'data-testid': 'tile-fields-trigger'
    }}
>
    {#if !compact}
        Show
    {/if}
    <!-- The aria-label gives the count, so the badge is hidden. -->
    <Badge
        variant="secondary"
        class="px-1.5 py-0"
        aria-hidden="true"
        data-testid="tile-fields-count"
    >
        {shownCount}
    </Badge>
</Button>
