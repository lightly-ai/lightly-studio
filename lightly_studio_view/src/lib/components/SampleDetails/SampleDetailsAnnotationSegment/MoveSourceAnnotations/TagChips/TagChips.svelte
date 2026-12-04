<script lang="ts">
    import { cn } from '$lib/utils';

    interface Props {
        tags: { tag_id: string; name: string }[];
        selectedTagId: string | undefined;
        /** Gets the clicked tag, or undefined when the selected tag is clicked again. */
        onSelect: (tagId: string | undefined) => void;
    }

    let { tags, selectedTagId, onSelect }: Props = $props();
</script>

{#if tags.length > 0}
    <div class="flex flex-col gap-1 border-t p-2">
        <span class="text-xs text-muted-foreground">Also add the image to tag</span>
        <div class="flex max-h-24 flex-wrap gap-1 overflow-y-auto">
            {#each tags as tag (tag.tag_id)}
                {@const isSelected = tag.tag_id === selectedTagId}
                <button
                    type="button"
                    aria-pressed={isSelected}
                    class={cn(
                        'rounded-full border px-2 py-0.5 text-xs',
                        isSelected
                            ? 'border-primary bg-primary text-primary-foreground'
                            : 'hover:bg-accent'
                    )}
                    onclick={() => onSelect(isSelected ? undefined : tag.tag_id)}
                    data-testid="move-source-annotations-tag"
                >
                    {tag.name}
                </button>
            {/each}
        </div>
    </div>
{/if}
