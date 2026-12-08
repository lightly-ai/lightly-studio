<script lang="ts">
    import { TileFieldMarker } from '$lib/components/TileFieldMarker';
    import { Button } from '$lib/components/ui/button';
    import { Checkbox } from '$lib/components/ui/checkbox';
    import * as Command from '$lib/components/ui/command';
    import type { TileFieldId } from '$lib/utils';
    import type { TileFieldGroup, TileFieldOption } from '../tileFieldGroups';

    interface Props {
        /** The fields shown when the menu opened, listed first. */
        showingOptions: TileFieldOption[];
        groups: TileFieldGroup[];
        selectedFieldIds: TileFieldId[];
        onToggle: (fieldId: TileFieldId) => void;
        onClear: () => void;
    }

    const { showingOptions, groups, selectedFieldIds, onToggle, onClear }: Props = $props();

    // The Command root selects the highlighted row on Enter, so keep Enter on Clear from reaching
    // it. The default stays, so Enter still clicks Clear.
    const keepEnterOnClear = (event: KeyboardEvent) => {
        if (event.key === 'Enter') event.stopPropagation();
    };
</script>

<!-- A field shows twice: in "Showing" and in its group. The prefix keeps the item values unique. -->
{#snippet row(option: TileFieldOption, valuePrefix: string)}
    {@const checked = selectedFieldIds.includes(option.id)}
    <Command.Item
        value="{valuePrefix}{option.id}"
        keywords={[option.label]}
        onSelect={() => onToggle(option.id)}
        aria-checked={checked}
        class="[&_svg]:size-3.5"
    >
        <!-- Only shows the state: the row takes the click, so the box is not focusable. -->
        <Checkbox {checked} tabindex={-1} aria-hidden="true" class="pointer-events-none" />
        <TileFieldMarker kind={option.kind} />
        <span class="truncate" title={option.label}>{option.label}</span>
    </Command.Item>
{/snippet}

<Command.Empty class="py-2 text-center">No matching fields</Command.Empty>
{#if showingOptions.length > 0}
    <Command.Group data-testid="tile-fields-showing">
        <div class="flex items-center justify-between px-2 py-1.5 text-xs font-medium">
            <span class="text-muted-foreground">
                Showing on thumbnails ({showingOptions.length})
            </span>
            <Button
                variant="link"
                size="sm"
                class="h-auto p-0 text-xs text-muted-foreground underline hover:text-foreground"
                onclick={onClear}
                onkeydown={keepEnterOnClear}
            >
                Clear
            </Button>
        </div>
        {#each showingOptions as option (option.id)}
            {@render row(option, 'showing:')}
        {/each}
    </Command.Group>
{/if}
{#each groups as group (group.label)}
    <Command.Group heading={group.label}>
        {#each group.options as option (option.id)}
            {@render row(option, '')}
        {/each}
    </Command.Group>
{/each}
