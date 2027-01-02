<script lang="ts">
    import { Button } from '#lib/components/index.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import PanelLeftOpen from '@lucide/svelte/icons/panel-left-open';

    const { toggleFilterPanelCollapsed } = useGlobalStorage();
</script>

<Button
    icon={PanelLeftOpen}
    variant="ghost"
    ariaLabel="Show filters"
    buttonProps={{
        onclick: toggleFilterPanelCollapsed,
        'aria-expanded': false,
        'data-testid': 'filter-panel-expand',
        class: 'h-8 gap-1.5 px-2 text-xs'
    }}
>
    Filters
</Button>
