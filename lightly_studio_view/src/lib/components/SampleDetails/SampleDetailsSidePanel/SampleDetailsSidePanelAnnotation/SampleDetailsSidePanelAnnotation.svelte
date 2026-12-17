<script lang="ts">
    import { useCanCreateAnnotationClass } from '$lib/hooks';
    import { CopyAnnotationToSource } from '$lib/components/CopyAnnotationToSource';
    import { cn, formatConfidence, trackClassCreatedInPicker } from '$lib/utils';
    import { page } from '$app/state';
    import SelectList from '$lib/components/SelectList/SelectList.svelte';
    import { getSelectionItems } from '$lib/components/SelectList/getSelectionItems';
    import { useAnnotation } from '$lib/hooks/useAnnotation/useAnnotation';
    import LabelNotFound from '$lib/components/LabelNotFound/LabelNotFound.svelte';
    import { useAnnotationLabels } from '$lib/hooks/useAnnotationLabels/useAnnotationLabels';
    import Trash2 from '@lucide/svelte/icons/trash-2';
    import Eye from '@lucide/svelte/icons/eye';
    import EyeOff from '@lucide/svelte/icons/eye-off';
    import Lock from '@lucide/svelte/icons/lock';
    import Unlock from '@lucide/svelte/icons/unlock';
    import { type AnnotationView } from '$lib/api/lightly_studio_local';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { addAnnotationLabelChangeToUndoStack } from '$lib/services/addAnnotationLabelChangeToUndoStack';
    import { useUpdateAnnotationsMutation } from '$lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation';
    import AnnotationColorLegend from '$lib/components/AnnotationColorLegend/AnnotationColorLegend.svelte';
    import { Tooltip } from '$lib/components/ui/tooltip';
    import { useAnnotationCollectionsFilter } from '$lib/hooks';
    import { TagChips, TagsEditor } from '$lib/components';
    import { isAnnotationLockable } from '$lib/utils';

    const {
        annotation,
        isSelected = false,
        onClick,
        onUpdate,
        onToggleShowAnnotation,
        onDeleteAnnotation,
        isHidden = false,
        onChangeAnnotationLabel,
        canHighlight = false,
        onClickSelectList,
        isLocked = false,
        onToggleLock,
        colorBySource
    }: {
        annotation: AnnotationView;
        isSelected: boolean;
        onClick: () => void;
        onUpdate: () => void;
        onToggleShowAnnotation: (e: MouseEvent) => void;
        onDeleteAnnotation: (e: MouseEvent) => void;
        onChangeAnnotationLabel?: (newLabel: string) => void | null | undefined;
        isHidden?: boolean;
        canHighlight?: boolean;
        onClickSelectList?: () => void;
        isLocked?: boolean;
        onToggleLock?: (e: MouseEvent) => void;
        // Whether annotations are currently colored by source instead of by label.
        // When undefined, falls back to the global rule (2+ sources selected in the
        // grid).
        colorBySource?: boolean;
    } = $props();

    const formatAnnotationType = (annotationType: string) => {
        switch (annotationType) {
            case 'object_detection':
                return 'Object Detection';
            case 'segmentation_mask':
                return 'Segmentation Mask';
            case 'classification':
                return 'Image Classification';
            default:
                return annotationType;
        }
    };

    const getAnnotationDimensions = (annotation: AnnotationView) => {
        const annotationWithDimensions =
            annotation.object_detection_details ||
            annotation.segmentation_details ||
            annotation.polygon_details;
        if (annotationWithDimensions) {
            const { width, height } = annotationWithDimensions;
            return `${Math.round(width)}x${Math.round(height)}px`;
        }
        return '';
    };

    const { isEditingMode } = page.data.globalStorage;
    const collectionId = $derived(page.params.collection_id!);
    const result = useAnnotationLabels(() => ({ collectionId }));
    const canCreateClass = useCanCreateAnnotationClass();
    const items = $derived(getSelectionItems(result.data || []));
    const { addReversibleAction } = useGlobalStorage();

    // Label colors only match the boxes on the image while they are not colored by
    // source. The colorBySource prop drives this on the details page; the global
    // selection rule is the fallback, mirroring the behavior of LabelsMenu.
    const { multipleSourcesVisible } = useAnnotationCollectionsFilter();
    const showLabelColorLegend = $derived(!(colorBySource ?? $multipleSourcesVisible));

    const annotationId = $derived(annotation.sample_id);

    // The parent passes the full annotation, so only use the hook to save edits.
    const { updateAnnotation, refetch } = useAnnotation(() => ({
        collectionId,
        annotationId,
        onUpdate,
        enabled: false
    }));

    const { updateAnnotations: updateAnnotationsRaw } = useUpdateAnnotationsMutation({
        getCollectionId: () => page.params.collection_id!
    });

    const annotationLabelName = $derived(annotation.annotation_label.annotation_label_name);
    const annotationTags = $derived(annotation.tags ?? []);

    const value = $derived.by(() => {
        const item = items.find((i) => i.value === annotationLabelName);
        return item ? item : { value: annotationLabelName, label: annotationLabelName };
    });
</script>

<div
    class={cn(
        'relative flex items-center gap-2 rounded-sm px-4 py-2 text-left align-baseline transition-colors',
        isSelected ? 'border border-accent-foreground/20 bg-accent' : 'bg-card hover:bg-accent/50',
        canHighlight ? 'border border-primary' : ''
    )}
>
    <button
        type="button"
        class="absolute inset-0 rounded-sm"
        aria-label={`Select ${annotationLabelName} annotation`}
        data-annotation-id={annotation.sample_id}
        onclick={onClick}
    ></button>
    <div
        class="pointer-events-none relative flex w-full min-w-0 items-stretch justify-between text-left"
    >
        <div class="w-full">
            <div class="flex min-w-0">
                <div class="flex min-w-0 flex-1 flex-col gap-1">
                    <div
                        class="flex w-full min-w-0 items-center gap-2 text-sm font-medium leading-5"
                        data-testid="sample-details-pannel-annotation-name"
                    >
                        {#if showLabelColorLegend}
                            <div class="h-4 shrink-0">
                                <AnnotationColorLegend
                                    labelName={annotationLabelName}
                                    className="h-4 w-4"
                                    selected={isSelected}
                                />
                            </div>
                        {/if}
                        <div class="flex min-w-0 flex-1 flex-col justify-center gap-1">
                            {#if $isEditingMode}
                                <div
                                    class="pointer-events-auto min-w-0"
                                    role="button"
                                    tabindex="0"
                                    onkeydown={(e) => {
                                        if (e.key === 'Enter' || e.key === ' ') {
                                            e.preventDefault();
                                            onClickSelectList?.();
                                        }
                                    }}
                                    onclick={(e) => {
                                        e.stopPropagation();
                                        (onClickSelectList ?? onClick)();
                                    }}
                                >
                                    <SelectList
                                        onCreate={trackClassCreatedInPicker}
                                        allowCreate={canCreateClass}
                                        {items}
                                        selectedItem={items.find((i) => i.value === value?.value)}
                                        name="annotation-label"
                                        placeholder={canCreateClass
                                            ? 'Select or create a class'
                                            : 'Select a class'}
                                        className="h-8 w-full min-w-0 px-3"
                                        contentClassName="w-full min-w-0"
                                        onSelect={async (item) => {
                                            addAnnotationLabelChangeToUndoStack({
                                                annotations: [
                                                    {
                                                        sample_id: annotationId,
                                                        annotation_label: {
                                                            annotation_label_name:
                                                                annotationLabelName
                                                        }
                                                    }
                                                ],
                                                nextLabelName: item.value,
                                                collectionId,
                                                addReversibleAction,
                                                updateAnnotations: (inputs, options) =>
                                                    updateAnnotationsRaw(
                                                        inputs,
                                                        undefined,
                                                        options
                                                    ),
                                                refresh: refetch
                                            });
                                            await updateAnnotation({
                                                annotation_id: annotationId,
                                                collection_id: collectionId,
                                                label_name: item.value
                                            });
                                            onChangeAnnotationLabel?.(item.value);
                                        }}
                                    >
                                        {#snippet notFound({ inputValue })}
                                            <LabelNotFound
                                                label={inputValue}
                                                allowCreate={canCreateClass}
                                            />
                                        {/snippet}
                                    </SelectList>
                                </div>
                            {:else}
                                <div class="flex h-8 w-full min-w-0 items-center overflow-hidden">
                                    <span class="truncate">{annotationLabelName}</span>
                                </div>
                            {/if}
                        </div>
                    </div>
                </div>
                <div
                    class="flex shrink-0 flex-col items-end justify-center gap-2 self-stretch pl-3"
                >
                    <div class="pointer-events-auto flex shrink-0 items-center gap-3">
                        {#if $isEditingMode && isAnnotationLockable(annotation)}
                            {#if isLocked}
                                <Tooltip
                                    content="Unlock annotation. Allows new brush strokes to paint over this mask again."
                                >
                                    <Lock
                                        class="size-4 text-primary"
                                        onclick={(e) => {
                                            e.stopPropagation();
                                            onToggleLock?.(e);
                                        }}
                                    />
                                </Tooltip>
                            {:else}
                                <Tooltip
                                    content="Lock annotation. Locked masks are protected: new brush strokes won't paint over or modify them."
                                >
                                    <Unlock
                                        class="size-4"
                                        onclick={(e) => {
                                            e.stopPropagation();
                                            onToggleLock?.(e);
                                        }}
                                    />
                                </Tooltip>
                            {/if}
                        {/if}
                        {#if isHidden}
                            <Tooltip content="Show annotation">
                                <EyeOff
                                    class="size-4 text-muted-foreground"
                                    onclick={onToggleShowAnnotation}
                                />
                            </Tooltip>
                        {:else}
                            <Tooltip content="Hide annotation">
                                <Eye class="size-4" onclick={onToggleShowAnnotation} />
                            </Tooltip>
                        {/if}

                        {#if $isEditingMode}
                            <CopyAnnotationToSource
                                {collectionId}
                                {annotation}
                                onCopied={onUpdate}
                            />
                            <Tooltip content="Delete annotation">
                                <Trash2
                                    class="size-4"
                                    onclick={(e) => {
                                        e.stopPropagation();
                                        onDeleteAnnotation(e);
                                    }}
                                />
                            </Tooltip>
                        {/if}
                    </div>
                </div>
            </div>
            {#if annotation.confidence != null}
                <div class="pt-1 text-xs text-muted-foreground">
                    Confidence: {formatConfidence(annotation.confidence)}
                </div>
            {/if}
            {#if annotation.object_track_number != null}
                <div class="pt-1">
                    <span class="text-xs text-muted-foreground">
                        Object Track ID: {annotation.object_track_number}
                    </span>
                </div>
            {/if}
            <div
                class={cn(
                    'flex w-full items-center justify-between',
                    annotation.object_track_number != null ? 'pt-0' : 'pt-1'
                )}
            >
                <span class="flex h-full items-center justify-center text-xs text-muted-foreground">
                    {formatAnnotationType(annotation.annotation_type)}
                    {#if getAnnotationDimensions(annotation)}
                        ({getAnnotationDimensions(annotation)})
                    {/if}
                </span>
            </div>
            <!-- An annotation is a sample of its annotation collection, so it is tagged like one.
                 The row reads its own annotation query first, so both it and the sample refetch. -->
            {#if isSelected}
                <!-- Only the tag buttons take clicks; the gaps still reach the row's select button. -->
                <TagsEditor
                    class="relative flex flex-col gap-1 pt-2 [&_button]:pointer-events-auto"
                    tags={annotationTags}
                    collectionId={annotation.annotation_collection_id}
                    sampleId={annotation.sample_id}
                    onRefetch={() => {
                        refetch();
                        onUpdate();
                    }}
                />
            {:else if annotationTags.length > 0}
                <div class="pt-2" data-testid="annotation-tags">
                    <TagChips tags={annotationTags} />
                </div>
            {/if}
        </div>
    </div>
</div>
