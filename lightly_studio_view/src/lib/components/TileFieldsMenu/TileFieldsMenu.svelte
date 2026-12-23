<script lang="ts">
    import * as Command from '#lib/components/ui/command/index.ts';
    import * as Popover from '#lib/components/ui/popover/index.ts';
    import { useTileFields } from '#lib/hooks/index.ts';
    import {
        getOptionsForFieldIds,
        isChangedFromDefault,
        tileFieldRowId,
        type TileFieldGrid
    } from './tileFieldGroups';
    import TileFieldOptionList from './TileFieldOptionList/TileFieldOptionList.svelte';
    import TileFieldsMenuTitle from './TileFieldsMenuTitle/TileFieldsMenuTitle.svelte';
    import TileFieldsTrigger from './TileFieldsTrigger/TileFieldsTrigger.svelte';

    interface Props {
        collectionId: string;
        grid: TileFieldGrid;
        compact: boolean;
    }

    const { collectionId, grid, compact }: Props = $props();

    // A short list is easy to scan, so it needs no search.
    const SEARCH_MIN_OPTIONS = 8;

    const { shownTileFields, toggleTileField, resetTileFields } = useTileFields();
    const selectedFieldIds = $derived($shownTileFields(collectionId, grid.defaultFieldIds));
    const isChanged = $derived(isChangedFromDefault(selectedFieldIds, grid));
    // Counts the fields with a row only: a stored field can lose its row, a deleted tag for example.
    const shownCount = $derived(getOptionsForFieldIds(selectedFieldIds, grid.groups).length);
    const hasSearch = $derived(
        grid.groups.flatMap((group) => group.options).length >= SEARCH_MIN_OPTIONS
    );
    let search = $state('');
    let searchInput = $state<HTMLInputElement | null>(null);
    let commandRoot = $state<HTMLDivElement | null>(null);
    // The value of the highlighted row. Without search, the list itself names it to screen readers.
    let highlighted = $state('');
    const activeRowId = $derived(
        hasSearch || !highlighted ? undefined : tileFieldRowId(highlighted)
    );

    // Matches the label only: the ids of all tag rows contain "tag", for example.
    const matchLabel = (_value: string, query: string, keywords: string[] = []): number =>
        keywords.some((label) => label.toLowerCase().includes(query.trim().toLowerCase())) ? 1 : 0;

    // The rows take the arrow keys and Enter only while the list or its search has focus.
    const focusFields = () => (searchInput ?? commandRoot)?.focus();

    const focusFieldsOnOpen = (event: Event) => {
        event.preventDefault();
        focusFields();
    };

    const resetFields = () => {
        resetTileFields(collectionId);
        focusFields();
    };

    const handleOpenChange = (open: boolean) => {
        if (open) search = '';
    };
</script>

<Popover.Root onOpenChange={handleOpenChange}>
    <Popover.Trigger>
        {#snippet child({ props })}
            <TileFieldsTrigger triggerProps={props} {compact} {shownCount} />
        {/snippet}
    </Popover.Trigger>
    <Popover.Content class="w-64 p-0" align="end" onOpenAutoFocus={focusFieldsOnOpen}>
        <TileFieldsMenuTitle {isChanged} onReset={resetFields} />
        <Command.Root
            filter={matchLabel}
            bind:ref={commandRoot}
            bind:value={highlighted}
            label="Fields shown on thumbnails"
            aria-activedescendant={activeRowId}
            class="outline-none"
        >
            {#if hasSearch}
                <Command.Input
                    bind:value={search}
                    bind:ref={searchInput}
                    placeholder="Search fields…"
                    aria-label="Search fields"
                    class="h-9"
                />
            {/if}
            <Command.List class="max-h-80 p-1">
                <TileFieldOptionList
                    groups={grid.groups}
                    {selectedFieldIds}
                    onToggle={(fieldId) =>
                        toggleTileField(collectionId, fieldId, grid.defaultFieldIds)}
                />
            </Command.List>
        </Command.Root>
    </Popover.Content>
</Popover.Root>
