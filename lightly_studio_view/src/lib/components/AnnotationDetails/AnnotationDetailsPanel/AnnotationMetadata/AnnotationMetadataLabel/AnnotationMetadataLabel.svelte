<script lang="ts">
    import { useCanCreateAnnotationClass } from '#lib/hooks/index.ts';
    import { trackClassCreatedInPicker } from '#lib/utils/index.ts';
    import { useAnnotationLabels } from '#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts';
    import SelectList from '#lib/components/SelectList/SelectList.svelte';
    import { useAnnotation } from '#lib/hooks/useAnnotation/useAnnotation.ts';
    import type { Readable } from 'svelte/store';
    import LabelNotFound from '#lib/components/LabelNotFound/LabelNotFound.svelte';
    import { getSelectionItems } from '#lib/components/SelectList/getSelectionItems.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { addAnnotationLabelChangeToUndoStack } from '#lib/services/addAnnotationLabelChangeToUndoStack.ts';
    import { useUpdateAnnotationsMutation } from '#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts';

    const {
        label,
        value: currentValue = $bindable(),
        isEditingMode,
        collectionId,
        annotationId,
        onUpdate,
        trackId
    }: {
        label: string;
        value: string;
        isEditingMode: Readable<boolean>;
        collectionId: string;
        annotationId: string;
        onUpdate?: () => void;
        trackId?: number | null;
    } = $props();

    const result = useAnnotationLabels(() => ({ collectionId }));
    const canCreateClass = useCanCreateAnnotationClass();
    const { addReversibleAction } = useGlobalStorage();

    const { updateAnnotation, refetch } = useAnnotation(() => ({
        collectionId,
        annotationId,
        onUpdate
    }));

    const { updateAnnotations: updateAnnotationsRaw } = useUpdateAnnotationsMutation({
        getCollectionId: () => collectionId
    });

    const items = $derived(getSelectionItems(result.data || []));

    const value = $derived(
        items.find((i) => i.value === currentValue) ?? { value: currentValue, label: currentValue }
    );
</script>

<span class="text-sm">{label}</span>

{#if $isEditingMode}
    <div class="min-w-0">
        <SelectList
            onCreate={trackClassCreatedInPicker}
            allowCreate={canCreateClass}
            {items}
            selectedItem={items.find((i) => i.value === value?.value)}
            name="annotation-label"
            placeholder={canCreateClass ? 'Select or create a class' : 'Select a class'}
            className="w-full min-w-0"
            contentClassName="w-full min-w-0"
            onSelect={(item) => {
                addAnnotationLabelChangeToUndoStack({
                    annotations: [
                        {
                            sample_id: annotationId,
                            annotation_label: { annotation_label_name: currentValue }
                        }
                    ],
                    nextLabelName: item.value,
                    collectionId,
                    addReversibleAction,
                    updateAnnotations: (inputs, options) =>
                        updateAnnotationsRaw(inputs, undefined, options),
                    refresh: refetch
                });

                updateAnnotation({
                    annotation_id: annotationId,
                    collection_id: collectionId,
                    label_name: item.value
                });
            }}
        >
            {#snippet notFound({ inputValue })}
                <LabelNotFound label={inputValue} allowCreate={canCreateClass} />
            {/snippet}
        </SelectList>
    </div>
{:else}
    <span class="break-all text-sm" data-testid="annotation-metadata-label">
        {currentValue}
        {#if trackId != null}
            <span class="font-mono text-xs opacity-80">#{trackId}</span>
        {/if}
    </span>
{/if}
