<script lang="ts">
    import { TileFieldMarker } from '#lib/components/TileFieldMarker/index.ts';
    import { Checkbox } from '#lib/components/ui/checkbox/index.ts';
    import * as Command from '#lib/components/ui/command/index.ts';
    import type { TileFieldId } from '#lib/utils/index.ts';
    import { tileFieldRowId, type TileFieldGroup } from '../tileFieldGroups';

    interface Props {
        groups: TileFieldGroup[];
        selectedFieldIds: TileFieldId[];
        onToggle: (fieldId: TileFieldId) => void;
    }

    const { groups, selectedFieldIds, onToggle }: Props = $props();
</script>

<Command.Empty class="py-2 text-center">No matching fields</Command.Empty>
{#each groups as group (group.label)}
    <Command.Group heading={group.label}>
        {#each group.options as option (option.id)}
            {@const checked = selectedFieldIds.includes(option.id)}
            <Command.Item
                id={tileFieldRowId(option.id)}
                value={option.id}
                keywords={[option.label]}
                onSelect={() => onToggle(option.id)}
                aria-checked={checked}
                class="[&_svg]:size-3.5"
            >
                <!-- Only shows the state: the row takes the click, so the box is not focusable. -->
                <Checkbox {checked} tabindex={-1} aria-hidden="true" class="pointer-events-none" />
                <!-- A fixed slot, so that all labels start at the same position. -->
                <span class="flex size-4 shrink-0 items-center justify-center">
                    <TileFieldMarker kind={option.kind} />
                </span>
                <span class="truncate" title={option.label}>{option.label}</span>
            </Command.Item>
        {/each}
    </Command.Group>
{/each}
