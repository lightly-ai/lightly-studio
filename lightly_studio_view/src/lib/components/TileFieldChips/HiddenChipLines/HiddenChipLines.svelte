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

<!-- A list of terms, so that screen readers keep each name apart from its values. -->
<dl class="grid grid-cols-[auto_1fr] gap-x-2">
    {#each [...textsByGroup] as [group, texts] (group)}
        <dt class="max-w-32 truncate text-muted-foreground">{group}</dt>
        <dd class="min-w-0 break-words">{texts.join(', ')}</dd>
    {/each}
</dl>
