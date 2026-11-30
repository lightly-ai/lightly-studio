<script lang="ts">
    import LayoutList from '@lucide/svelte/icons/layout-list';
    import { Button } from '$lib/components';
    import TileFieldMarker from '$lib/components/TileFieldMarker/TileFieldMarker.svelte';
    import { Checkbox } from '$lib/components/ui/checkbox';
    import { Input } from '$lib/components/ui/input';
    import * as Popover from '$lib/components/ui/popover';
    import {
        getCollectionTileFields,
        getSourceId,
        getTileFieldKind,
        useTileFields
    } from '$lib/hooks/useTileFields/useTileFields';
    import {
        filterTileFieldGroups,
        getShowingGroup,
        getShownTileFields,
        type TileFieldGroup,
        type TileFieldOption
    } from './getTileFieldOptions';

    interface Props {
        collectionId: string;
        groups: TileFieldGroup[];
        compact: boolean;
    }

    const { collectionId, groups, compact }: Props = $props();

    const { tileFields, toggleTileField, clearTileFields } = useTileFields();
    const ticked = $derived(getCollectionTileFields($tileFields, collectionId));
    // Fields stored for options that no longer exist do not count as shown.
    const hasShownFields = $derived(getShownTileFields(ticked, groups).length > 0);
    let search = $state('');
    const visibleGroups = $derived(filterTileFieldGroups(groups, search));
    // The fields shown when the menu opened. Ticking a row does not move it until the next open.
    let showingIds = $state<string[]>([]);
    const showing = $derived(getShowingGroup(showingIds, visibleGroups));

    const clearFields = () => {
        clearTileFields(collectionId);
        showingIds = [];
    };

    const handleOpenChange = (open: boolean) => {
        if (!open) return;
        search = '';
        showingIds = getShownTileFields(ticked, groups);
    };
</script>

{#snippet optionRow(option: TileFieldOption)}
    <label
        class="flex min-h-8 cursor-pointer items-center gap-2 rounded px-2 text-sm hover:bg-accent"
    >
        <Checkbox
            checked={ticked.includes(option.id)}
            onCheckedChange={() => toggleTileField(collectionId, option.id)}
        />
        <!-- Only a single source has a color of its own; "Classes" has none. -->
        <TileFieldMarker
            kind={getTileFieldKind(option.id)}
            name={getSourceId(option.id) === undefined ? undefined : option.label}
        />
        <span class="truncate" title={option.label}>{option.label}</span>
    </label>
{/snippet}

<!-- Each opening starts with an empty search and a fresh Showing group. -->
<Popover.Root onOpenChange={handleOpenChange}>
    <Popover.Trigger>
        {#snippet child({ props })}
            <Button
                variant="ghost"
                ariaLabel="Show on tiles"
                buttonProps={{ ...props, size: 'sm', 'data-testid': 'tile-fields-trigger' }}
            >
                <span class="relative">
                    <LayoutList class="size-4" />
                    {#if hasShownFields}
                        <span
                            class="absolute -right-0.5 -top-0.5 size-2 rounded-full bg-primary"
                            data-testid="tile-fields-active-dot"
                        ></span>
                    {/if}
                </span>
                {#if !compact}
                    Show on tiles
                {/if}
            </Button>
        {/snippet}
    </Popover.Trigger>
    <Popover.Content class="flex max-h-96 w-64 flex-col p-1" align="end">
        <Input
            value={search}
            oninput={(event) => (search = event.currentTarget.value)}
            placeholder="Search fields…"
            aria-label="Search fields"
            class="h-8"
            wrapperClass="mb-1 shrink-0"
        />
        <div class="min-h-0 flex-1 overflow-y-auto">
            {#if showing.length > 0}
                <div data-testid="tile-fields-showing">
                    <div
                        class="flex items-center justify-between px-2 pb-1 pt-2 text-xs font-medium text-muted-foreground"
                    >
                        Showing on tiles ({showing.length})
                        <button
                            type="button"
                            class="underline hover:text-foreground"
                            onclick={clearFields}
                        >
                            Clear
                        </button>
                    </div>
                    {#each showing as option (option.id)}
                        {@render optionRow(option)}
                    {/each}
                </div>
            {/if}
            {#each visibleGroups as group (group.label)}
                <div
                    class="flex items-center gap-1.5 px-2 pb-1 pt-2 text-xs font-medium text-muted-foreground"
                >
                    <TileFieldMarker kind={group.kind} />
                    {group.label}
                </div>
                {#each group.options as option (option.id)}
                    {@render optionRow(option)}
                {/each}
            {:else}
                <div class="px-2 py-2 text-sm text-muted-foreground">No matching fields</div>
            {/each}
        </div>
    </Popover.Content>
</Popover.Root>
