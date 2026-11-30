<script lang="ts">
    import LayoutList from '@lucide/svelte/icons/layout-list';
    import { Button } from '$lib/components';
    import { Checkbox } from '$lib/components/ui/checkbox';
    import { Input } from '$lib/components/ui/input';
    import * as Popover from '$lib/components/ui/popover';
    import {
        getCollectionTileFields,
        useTileFields
    } from '$lib/hooks/useTileFields/useTileFields';
    import {
        filterTileFieldGroups,
        getShownTileFields,
        type TileFieldGroup
    } from './getTileFieldOptions';

    interface Props {
        collectionId: string;
        groups: TileFieldGroup[];
        compact: boolean;
    }

    const { collectionId, groups, compact }: Props = $props();

    const { tileFields, toggleTileField } = useTileFields();
    const ticked = $derived(getCollectionTileFields($tileFields, collectionId));
    // Fields stored for options that no longer exist do not count as shown.
    const hasShownFields = $derived(getShownTileFields(ticked, groups).length > 0);
    let search = $state('');
    const visibleGroups = $derived(filterTileFieldGroups(groups, search));
</script>

{#snippet optionRow(option: { id: string; label: string })}
    <label
        class="flex min-h-8 cursor-pointer items-center gap-2 rounded px-2 text-sm hover:bg-accent"
    >
        <Checkbox
            checked={ticked.includes(option.id)}
            onCheckedChange={() => toggleTileField(collectionId, option.id)}
        />
        <span class="truncate" title={option.label}>{option.label}</span>
    </label>
{/snippet}

<!-- Each opening starts with an empty search. -->
<Popover.Root onOpenChange={(open) => open && (search = '')}>
    <Popover.Trigger>
        {#snippet child({ props })}
            <Button
                variant="ghost"
                icon={LayoutList}
                ariaLabel="Show on tiles"
                buttonProps={{ ...props, size: 'sm', 'data-testid': 'tile-fields-trigger' }}
            >
                {#if !compact}
                    Show on tiles
                {/if}
                {#if hasShownFields}
                    <span
                        class="absolute right-1 top-1 size-2 rounded-full bg-primary"
                        data-testid="tile-fields-active-dot"
                    ></span>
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
            {#each visibleGroups as group (group.label)}
                <div class="px-2 pb-1 pt-2 text-xs font-medium text-muted-foreground">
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
