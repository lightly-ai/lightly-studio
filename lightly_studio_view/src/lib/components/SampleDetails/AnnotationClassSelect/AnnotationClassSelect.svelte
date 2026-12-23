<script lang="ts">
    import { useAnnotationLabels } from '#lib/hooks/index.ts';
    import { useCanCreateAnnotationClass } from '#lib/hooks/index.ts';
    import { LabelNotFound } from '#lib/components/LabelNotFound/index.ts';
    import { SelectList } from '#lib/components/SelectList/index.ts';
    import { getSelectionItems } from '#lib/components/SelectList/getSelectionItems.ts';
    import type { ListItem } from '#lib/components/SelectList/types.ts';
    import { cn, trackClassCreatedInPicker } from '#lib/utils/index.ts';

    interface Props {
        collectionId: string;
        value?: string | null;
        onChange: (value: string) => void;
        className?: string;
    }

    let { collectionId, value = null, onChange, className = '' }: Props = $props();
    const labelId = $props.id();
    const annotationLabels = useAnnotationLabels(() => ({ collectionId }));
    const canCreateClass = useCanCreateAnnotationClass();
    const items = $derived(getSelectionItems(annotationLabels.data ?? []));
    const selectedItem = $derived.by((): ListItem | undefined => {
        if (value == null) return undefined;
        return items.find((item) => item.value === value) ?? { value, label: value };
    });
</script>

<span id={labelId} class="text-xs font-medium text-muted-foreground">Annotation class</span>
<SelectList
    onCreate={trackClassCreatedInPicker}
    allowCreate={canCreateClass}
    {items}
    {selectedItem}
    name="annotation-class"
    labelledBy={labelId}
    label="Choose a class"
    placeholder="Select an annotation class"
    className={cn(
        'w-full border border-muted-foreground/60 hover:border-foreground focus-visible:ring-2 focus-visible:ring-primary',
        className
    )}
    contentClassName="w-full"
    isLoading={annotationLabels.isLoading}
    onSelect={(item) => onChange(item.value)}
>
    {#snippet notFound({ inputValue })}
        <LabelNotFound label={inputValue} allowCreate={canCreateClass} />
    {/snippet}
</SelectList>
