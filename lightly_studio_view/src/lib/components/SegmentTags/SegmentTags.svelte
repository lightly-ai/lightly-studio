<script lang="ts">
    import { untrack } from 'svelte';
    import { Button, Segment } from '#lib/components/index.ts';
    import TagsIcon from '@lucide/svelte/icons/tags';
    import X from '@lucide/svelte/icons/x';
    import { useTags, useAddTagToSample } from '#lib/hooks/index.ts';
    import { useRemoveTagFromSample } from '#lib/hooks/index.ts';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import { useEditLock } from '#lib/hooks/index.ts';
    import { toast } from 'svelte-sonner';
    import AddTagPopover from './AddTagPopover.svelte';

    interface TagItem {
        tag_id?: string;
        name: string;
    }

    interface Props {
        tags: TagItem[];
        collectionId: string;
        sampleId: string;
        onRefetch?: () => void;
        title?: string;
    }

    let { tags, collectionId, sampleId, onRefetch = () => {}, title = 'Tags' }: Props = $props();

    const { user } = useAuth();
    const { isEditLocked } = useEditLock();
    const canManageTags = $derived(hasMinimumRole(user?.role, 'labeler') && !$isEditLocked);

    const { removeTagFromSample } = useRemoveTagFromSample({ getCollectionId: () => collectionId });

    let removingTagIds = $state(new Set<string>());

    async function handleRemoveTag(tagId: string) {
        removingTagIds = new Set(removingTagIds).add(tagId);
        try {
            await removeTagFromSample(sampleId, tagId);
        } catch {
            toast.error('Failed to remove tag. Please try again.');
            return;
        } finally {
            const remaining = new Set(removingTagIds);
            remaining.delete(tagId);
            removingTagIds = remaining;
        }
        onRefetch();
    }

    const { tags: allCollectionTags, loadTags } = useTags({
        collection_id: () => collectionId,
        autoLoad: false
    });
    // Only the add button needs the tags of the collection.
    $effect.pre(() => {
        if (canManageTags && collectionId) void untrack(loadTags);
    });

    const {
        busy: addTagBusy,
        addExisting,
        createAndAdd
    } = useAddTagToSample({
        getCollectionId: () => collectionId,
        getSampleId: () => sampleId,
        onRefetch: (...args) => onRefetch(...args),
        onTagsRefetch: () => loadTags()
    });

    const options = $derived(
        $allCollectionTags.filter(
            (t) =>
                !tags.some(
                    (existing) =>
                        existing.tag_id === t.tag_id ||
                        existing.name.trim().toLowerCase() === t.name.trim().toLowerCase()
                )
        )
    );

    const attachedTagNames = $derived(new Set(tags.map((t) => t.name.trim().toLowerCase())));

    function handleSelect(name: string) {
        const trimmed = name.trim();
        const normalized = trimmed.toLowerCase();

        if (attachedTagNames.has(normalized)) return;

        const existing = options.find((t) => t.name.toLowerCase() === normalized);
        if (existing) {
            void addExisting(existing);
        } else {
            void createAndAdd(trimmed);
        }
    }
</script>

<Segment {title} icon={TagsIcon}>
    <div class="flex flex-wrap gap-1">
        {#each tags as tag, index (tag.tag_id ?? `${tag.name}-${index}`)}
            <div class="inline-flex items-center gap-1 rounded-lg bg-card px-2 py-1 text-xs">
                <span data-testid="segment-tag-name">{tag.name}</span>
                {#if canManageTags && tag.tag_id}
                    <Button
                        icon={X}
                        ariaLabel={`Remove tag ${tag.name}`}
                        isPending={removingTagIds.has(tag.tag_id)}
                        buttonProps={{
                            size: 'sm',
                            class: 'size-6 rounded-full p-1 text-muted-foreground hover:text-destructive-text',
                            'data-testid': `remove-tag-${tag.name}`,
                            onclick: (event) => {
                                event.stopPropagation();
                                void handleRemoveTag(tag.tag_id!);
                            }
                        }}
                    />
                {/if}
            </div>
        {/each}
    </div>

    {#if canManageTags}
        <AddTagPopover {options} {attachedTagNames} busy={$addTagBusy} onSelect={handleSelect} />
    {/if}
</Segment>
