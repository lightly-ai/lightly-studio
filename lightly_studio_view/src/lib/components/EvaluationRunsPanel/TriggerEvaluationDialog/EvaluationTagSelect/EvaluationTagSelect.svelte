<script lang="ts">
    import { Label } from '$lib/components/ui/label';
    import Select from '$lib/components/Select/Select.svelte';
    import { useTags } from '$lib/hooks';
    import { untrack } from 'svelte';

    interface Props {
        collectionId: string;
        /** The selected tag, or undefined to evaluate all images. */
        value: string | undefined;
        onValueChange: (tagId: string | undefined) => void;
    }

    let { collectionId, value, onValueChange }: Props = $props();

    const { tags } = useTags({ collection_id: untrack(() => collectionId) });
    const tagItems = $derived($tags.map((tag) => ({ value: tag.tag_id, label: tag.name })));
</script>

<div class="grid gap-2">
    <Label class="text-foreground">Tag (optional)</Label>
    <Select
        items={tagItems}
        {value}
        placeholder="All images"
        allowDeselect
        onValueChange={(tagId) => onValueChange(tagId || undefined)}
        testId="evaluation-tag-select"
    />
</div>
