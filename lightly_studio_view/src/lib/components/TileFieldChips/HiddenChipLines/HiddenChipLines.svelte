<script lang="ts">
    import type { TileChip } from '../getTileChips';

    interface Props {
        /** In chip order, so the lines are in chip order too. */
        chips: Pick<TileChip, 'kind' | 'group' | 'text'>[];
    }

    interface Line {
        group: string;
        texts: string[];
    }

    const { chips }: Props = $props();

    // Keyed by kind too, so that a metadata key named "Tags" gets a line of its own.
    const lines = $derived(
        chips.reduce((linesByKey, { kind, group, text }) => {
            const key = `${kind}:${group}`;
            const texts = linesByKey.get(key)?.texts ?? [];
            return linesByKey.set(key, { group, texts: [...texts, text] });
        }, new Map<string, Line>())
    );
</script>

<!-- A list of terms, so that screen readers keep each name apart from its values. -->
<dl class="grid grid-cols-[auto_1fr] gap-x-2">
    {#each [...lines] as [key, { group, texts }] (key)}
        <dt class="max-w-40 break-words text-muted-foreground">{group}</dt>
        <dd class="min-w-0 break-words">{texts.join(', ')}</dd>
    {/each}
</dl>
