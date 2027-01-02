<script lang="ts">
    import { useCanCreateAnnotationClass } from '#lib/hooks/index.ts';
    import { trackClassCreatedInPicker } from '#lib/utils/index.ts';
    import { useAnnotationLabels } from '#lib/hooks/index.ts';
    import { SelectList } from '#lib/components/SelectList/index.ts';
    import type { ListItem } from '#lib/components/SelectList/types.ts';
    import LabelNotFound from '#lib/components/LabelNotFound/LabelNotFound.svelte';
    import { getSelectionItems } from '#lib/components/SelectList/getSelectionItems.ts';

    interface Props {
        collectionId: string;
        currentLabel: string;
        onSelect: (labelName: string) => void | Promise<void>;
    }

    let { collectionId, currentLabel, onSelect }: Props = $props();

    const labelsResult = useAnnotationLabels(() => ({ collectionId }));
    const canCreateClass = useCanCreateAnnotationClass();
    const items = $derived(getSelectionItems(labelsResult.data ?? []));

    function itemForLabel(label: string): ListItem {
        return items.find((i) => i.value === label) ?? { value: label, label };
    }

    let selectedItem: ListItem | undefined = $state();

    $effect(() => {
        selectedItem = itemForLabel(currentLabel);
    });

    async function handleSelect(item: ListItem) {
        try {
            await onSelect(item.value);
        } catch {
            selectedItem = itemForLabel(currentLabel);
        }
    }
</script>

<SelectList
    onCreate={trackClassCreatedInPicker}
    allowCreate={canCreateClass}
    {items}
    bind:selectedItem
    name="annotation-label"
    placeholder={canCreateClass ? 'Select or create a class' : 'Select a class'}
    className="w-full min-w-0"
    contentClassName="w-full min-w-0"
    onSelect={handleSelect}
>
    {#snippet notFound({ inputValue })}
        <LabelNotFound label={inputValue} allowCreate={canCreateClass} />
    {/snippet}
</SelectList>
