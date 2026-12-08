<script lang="ts">
    import PanelBottom from '@lucide/svelte/icons/panel-bottom';
    import { Button } from '$lib/components';
    import { Badge } from '$lib/components/ui/badge';
    import * as Command from '$lib/components/ui/command';
    import * as Popover from '$lib/components/ui/popover';
    import { useTileFields } from '$lib/hooks';
    import type { TileFieldId } from '$lib/utils';
    import { getOptionsForFieldIds, type TileFieldGrid } from './tileFieldGroups';
    import TileFieldOptionList from './TileFieldOptionList/TileFieldOptionList.svelte';

    interface Props {
        collectionId: string;
        grid: TileFieldGrid;
        compact: boolean;
    }

    const { collectionId, grid, compact }: Props = $props();

    const { shownTileFields, toggleTileField, clearTileFields } = useTileFields();
    const selectedFieldIds = $derived($shownTileFields(collectionId, grid.defaultFieldIds));
    // Counts the fields with a row, as "Showing on thumbnails (N)" does.
    const shownCount = $derived(getOptionsForFieldIds(selectedFieldIds, grid.groups).length);
    const triggerLabel = $derived(
        shownCount > 0
            ? `Show on thumbnails, ${shownCount} ${shownCount === 1 ? 'field' : 'fields'} shown`
            : 'Show on thumbnails'
    );
    let search = $state('');
    let searchInput = $state<HTMLInputElement | null>(null);
    // The fields shown when the menu opened. Ticking a row does not move it until the next open.
    let fieldIdsAtOpen = $state<TileFieldId[]>([]);
    // Hidden during a search, so that each matching field shows once.
    const showingOptions = $derived(
        search.trim() === '' ? getOptionsForFieldIds(fieldIdsAtOpen, grid.groups) : []
    );

    // Matches the label only: the ids of all tag rows contain "tag", for example.
    const matchLabel = (_value: string, query: string, keywords: string[] = []): number =>
        keywords.some((label) => label.toLowerCase().includes(query.trim().toLowerCase())) ? 1 : 0;

    const clearFields = () => {
        clearTileFields(collectionId);
        fieldIdsAtOpen = [];
        searchInput?.focus();
    };

    const handleOpenChange = (open: boolean) => {
        if (!open) return;
        search = '';
        fieldIdsAtOpen = selectedFieldIds;
    };
</script>

<Popover.Root onOpenChange={handleOpenChange}>
    <Popover.Trigger>
        {#snippet child({ props })}
            <Button
                variant="ghost"
                ariaLabel={triggerLabel}
                buttonProps={{ ...props, size: 'sm', 'data-testid': 'tile-fields-trigger' }}
            >
                <PanelBottom class="size-4" />
                {#if !compact}
                    Show on thumbnails
                {/if}
                {#if shownCount > 0}
                    <Badge variant="secondary" class="px-1.5 py-0" data-testid="tile-fields-count">
                        {shownCount}
                    </Badge>
                {/if}
            </Button>
        {/snippet}
    </Popover.Trigger>
    <Popover.Content class="w-64 p-0" align="end">
        <Command.Root filter={matchLabel}>
            <Command.Input
                bind:value={search}
                bind:ref={searchInput}
                placeholder="Search fields…"
                aria-label="Search fields"
                class="h-9"
            />
            <Command.List class="max-h-80 p-1">
                <TileFieldOptionList
                    {showingOptions}
                    groups={grid.groups}
                    {selectedFieldIds}
                    onToggle={(fieldId) =>
                        toggleTileField(collectionId, fieldId, grid.defaultFieldIds)}
                    onClear={clearFields}
                />
            </Command.List>
        </Command.Root>
    </Popover.Content>
</Popover.Root>
