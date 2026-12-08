<script lang="ts">
    import type { TileChip } from '../getTileChips';

    interface Props {
        /** In chip order, so the lines are in chip order too. */
        chips: Pick<TileChip, 'group' | 'text'>[];
    }

    const { chips }: Props = $props();

    const textsByGroup = $derived(
        chips.reduce(
            (texts, chip) => texts.set(chip.group, [...(texts.get(chip.group) ?? []), chip.text]),
            new Map<string, string[]>()
        )
    );
</script>

<div class="grid grid-cols-[auto_1fr] gap-x-2">
    {#each [...textsByGroup] as [group, texts] (group)}
        <span class="text-muted-foreground">{group}</span>
        <span>{texts.join(', ')}</span>
    {/each}
</div>
