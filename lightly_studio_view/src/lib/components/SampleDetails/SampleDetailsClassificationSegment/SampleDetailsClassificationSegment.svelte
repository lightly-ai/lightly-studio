<script lang="ts">
    import { AnnotationTargetCaption } from '#lib/components/SampleDetails/AnnotationTargetCaption/index.ts';
    import { useCanCreateAnnotationClass } from '#lib/hooks/index.ts';
    import { CopyAnnotationToSource } from '#lib/components/CopyAnnotationToSource/index.ts';
    // TODO (Mihnea, 06/2026): Refactor this component, as it is way past the 100-line guideline.
    import {
        AnnotationType,
        type AnnotationCreateInput,
        type AnnotationView
    } from '#lib/api/lightly_studio_local/index.ts';
    import { Button, SampleDetailsAnnotationSourceGroup, Segment } from '#lib/components/index.ts';
    import LabelNotFound from '#lib/components/LabelNotFound/LabelNotFound.svelte';
    import SelectList from '#lib/components/SelectList/SelectList.svelte';
    import { getSelectionItems } from '#lib/components/SelectList/getSelectionItems.ts';
    import {
        cn,
        countVisibleSources,
        formatConfidence,
        resolveEffectiveColorBySource,
        trackClassCreatedInPicker
    } from '#lib/utils/index.ts';
    import { addAnnotationCreateToUndoStack } from '#lib/services/addAnnotationCreateToUndoStack.ts';
    import { addAnnotationDeleteToUndoStack } from '#lib/services/addAnnotationDeleteToUndoStack.ts';
    import { addAnnotationLabelChangeToUndoStack } from '#lib/services/addAnnotationLabelChangeToUndoStack.ts';
    import {
        isAnnotationSourceBlocked,
        useAnnotationCollections,
        useAnnotationCollectionsFilter
    } from '#lib/hooks/index.ts';
    import {
        computeSeededHiddenIds,
        groupAnnotationsBySource,
        isSourceGroupInitiallyOpen
    } from '../SampleDetailsAnnotationSegment/SampleDetailsAnnotationSegment.helpers';
    import { useAnnotationLabels } from '#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts';
    import { useCreateAnnotation } from '#lib/hooks/useCreateAnnotation/useCreateAnnotation.ts';
    import { getCreateLabelErrorMessage, useCreateLabel } from '#lib/hooks/index.ts';
    import { useDeleteAnnotation } from '#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import type { EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';
    import { useUpdateAnnotationsMutation } from '#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import { useEditLock } from '#lib/hooks/index.ts';
    import { useCollectionWithChildren } from '#lib/hooks/useCollection/useCollection.ts';
    import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import { useSettings } from '#lib/hooks/index.ts';
    import AnnotationColorLegend from '#lib/components/AnnotationColorLegend/AnnotationColorLegend.svelte';
    import { page } from '$app/state';
    import Trash2 from '@lucide/svelte/icons/trash-2';
    import { toast } from 'svelte-sonner';
    type SampleDetailsClassificationSegmentProps = {
        collectionId: string;
        annotations: AnnotationView[];
        refetch: () => void;
        sampleId: string;
    };

    let { collectionId, annotations, refetch, sampleId }: SampleDetailsClassificationSegmentProps =
        $props();

    const { isEditingMode, addReversibleAction } = useGlobalStorage();
    const { enforceColoringByClassStore } = useSettings();
    const { user } = useAuth();
    const { isEditLocked } = useEditLock();
    const canEdit = $derived(hasMinimumRole(user?.role, 'labeler') && !$isEditLocked);

    const annotationLabels = useAnnotationLabels(() => ({ collectionId }));
    const canCreateClass = useCanCreateAnnotationClass();
    const { createAnnotation } = useCreateAnnotation({ getCollectionId: () => collectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId: () => collectionId });
    const { createLabel } = useCreateLabel({ getCollectionId: () => collectionId });
    // The undo stack sends request options in place of the collection ID.
    const deleteAnnotationWithOptions = (
        annotationId: string,
        annotationType: string,
        options: EditRequestOptions
    ) => deleteAnnotation(annotationId, annotationType, undefined, options);
    const { updateAnnotations } = useUpdateAnnotationsMutation({
        getCollectionId: () => collectionId
    });
    const { context: annotationLabelContext, setLastCreatedAnnotationId } =
        useAnnotationLabelContext();
    const datasetId = $derived(page.params.dataset_id!);
    const { refetch: refetchRootCollection } = useCollectionWithChildren({
        getCollectionId: () => datasetId
    });

    const items = $derived(getSelectionItems(annotationLabels.data || []));

    const classificationAnnotations = $derived.by(() => {
        return annotations
            ? [...annotations]
                  .filter(
                      (annotation) => annotation.annotation_type === AnnotationType.CLASSIFICATION
                  )
                  .sort((a, b) =>
                      a.annotation_label.annotation_label_name.localeCompare(
                          b.annotation_label?.annotation_label_name
                      )
                  )
            : [];
    });

    const annotationCollectionsQuery = useAnnotationCollections(() => ({ collectionId }));
    const { isSourceVisible } = useAnnotationCollectionsFilter();
    const annotationSources = $derived(annotationCollectionsQuery.data ?? []);
    const isGrouped = $derived(annotationSources.length > 1);
    const sourceGroups = $derived(
        isGrouped ? groupAnnotationsBySource(classificationAnnotations, annotationSources) : []
    );

    // Hidden set implied by the grid filter, as a derived so it's readable at mount (unlike
    // the effect-written `annotationsIdsToHide`); drives the seed and the initial collapse.
    const seededHiddenIds = $derived(
        computeSeededHiddenIds(classificationAnnotations, $isSourceVisible)
    );

    // Local visibility changes must not alter source colors or card layout.
    const colorBySource = $derived(
        resolveEffectiveColorBySource({
            multipleSourcesVisible: countVisibleSources(classificationAnnotations) >= 2,
            enforceColoringByClass: $enforceColoringByClassStore
        })
    );

    // Ids of classifications with a delete request in flight, so repeated clicks cannot
    // issue concurrent deletes or push the same annotation onto the undo stack twice.
    let deletingAnnotationIds = $state<string[]>([]);

    const handleDeleteAnnotation = async (annotationId: string) => {
        if (!annotationLabels.data) return;

        const annotation = annotations?.find((a) => a.sample_id === annotationId);
        if (!annotation) return;

        if (deletingAnnotationIds.includes(annotationId)) return;
        deletingAnnotationIds = [...deletingAnnotationIds, annotationId];

        try {
            await deleteAnnotation(annotationId, annotation.annotation_type);
            addAnnotationDeleteToUndoStack({
                annotation,
                labels: annotationLabels.data!,
                sources: annotationSources,
                addReversibleAction,
                createAnnotation,
                deleteAnnotation: deleteAnnotationWithOptions,
                refetch
            });
            toast.success('Classification deleted successfully');
            refetch();
        } catch (error) {
            toast.error('Failed to delete classification. Please try again.');
            console.error('Error deleting classification:', error);
        } finally {
            deletingAnnotationIds = deletingAnnotationIds.filter((id) => id !== annotationId);
        }
    };

    const createClassificationAnnotation = async (labelName: string) => {
        if (!annotationLabels.data) return false;
        if (isAnnotationSourceBlocked(annotationLabelContext)) return false;

        try {
            let label = annotationLabels.data.find(
                (labelItem) => labelItem.annotation_label_name === labelName
            );

            if (!label) {
                label = await createLabel({
                    dataset_id: datasetId,
                    annotation_label_name: labelName
                });
            }

            const input: AnnotationCreateInput = {
                parent_sample_id: sampleId,
                annotation_type: AnnotationType.CLASSIFICATION,
                annotation_label_id: label.annotation_label_id!,
                annotation_collection_name: annotationLabelContext.annotationSource ?? undefined
            };
            const newAnnotation = await createAnnotation(input);

            if (annotations.length === 0) {
                refetchRootCollection();
            }

            addAnnotationCreateToUndoStack({
                annotation: newAnnotation,
                addReversibleAction,
                deleteAnnotation: deleteAnnotationWithOptions,
                refetch,
                redoWith: { createAnnotation, input }
            });

            refetch();
            // Keep the (possibly brand-new) source group expanded for the just-created
            // classification instead of letting the grid-filter seed collapse it.
            setLastCreatedAnnotationId(newAnnotation.sample_id);
            toast.success('Classification created successfully');
            return true;
        } catch (error) {
            toast.error(
                getCreateLabelErrorMessage(
                    error,
                    'Failed to create classification. Please try again.'
                )
            );
            console.error('Error creating classification:', error);
            return false;
        }
    };

    const updateClassificationLabel = async (annotation: AnnotationView, labelName: string) => {
        try {
            await updateAnnotations([
                {
                    annotation_id: annotation.sample_id,
                    collection_id: collectionId,
                    label_name: labelName
                }
            ]);
            addAnnotationLabelChangeToUndoStack({
                annotations: [
                    {
                        sample_id: annotation.sample_id,
                        annotation_label: {
                            annotation_label_name: annotation.annotation_label.annotation_label_name
                        }
                    }
                ],
                nextLabelName: labelName,
                collectionId,
                addReversibleAction,
                updateAnnotations: (inputs, options) =>
                    updateAnnotations(inputs, undefined, options),
                refresh: refetch
            });
            refetch();
        } catch (error) {
            toast.error('Failed to update classification label. Please try again.');
            console.error('Error updating classification label:', error);
        }
    };

    const getLabelValue = (annotation: AnnotationView) => {
        const currentValue = annotation.annotation_label.annotation_label_name;
        const item = items.find((i) => i.value === currentValue);
        return item ?? { value: currentValue, label: currentValue };
    };

    let draftCounter = 0;
    let draftClassifications = $state<string[]>([]);

    const addDraftClassification = () => {
        draftCounter += 1;
        draftClassifications = [...draftClassifications, `draft-${Date.now()}-${draftCounter}`];
    };

    const removeDraftClassification = (draftId: string) => {
        draftClassifications = draftClassifications.filter((id) => id !== draftId);
    };

    $effect(() => {
        if (!sampleId) return;
        draftClassifications = [];
    });
</script>

{#snippet classificationRow(annotation: AnnotationView)}
    <div
        class="flex w-full items-center justify-between gap-2 rounded-sm bg-card px-4 py-2 text-left"
        data-annotation-id={annotation.sample_id}
    >
        <span class="flex min-w-0 flex-1 flex-col gap-1">
            <span class="flex min-w-0 items-center gap-2 text-sm font-medium">
                {#if !colorBySource}
                    <div class="h-4 shrink-0">
                        <AnnotationColorLegend
                            labelName={annotation.annotation_label.annotation_label_name}
                            className="h-4 w-4"
                            selected={false}
                        />
                    </div>
                {/if}
                <span class="flex min-w-0 flex-1 flex-col gap-1">
                    {#if $isEditingMode}
                        <SelectList
                            onCreate={trackClassCreatedInPicker}
                            allowCreate={canCreateClass}
                            {items}
                            selectedItem={items.find(
                                (i) => i.value === getLabelValue(annotation)?.value
                            )}
                            name="classification-label"
                            placeholder={canCreateClass
                                ? 'Select or create a class'
                                : 'Select a class'}
                            className="h-8 w-full min-w-0 px-3"
                            contentClassName="w-full min-w-0"
                            onSelect={async (item) => {
                                await updateClassificationLabel(annotation, item.value);
                            }}
                        >
                            {#snippet notFound({ inputValue })}
                                <LabelNotFound label={inputValue} allowCreate={canCreateClass} />
                            {/snippet}
                        </SelectList>
                    {:else}
                        <span class="flex h-8 min-w-0 items-center">
                            <span class="truncate">
                                {annotation.annotation_label.annotation_label_name}
                            </span>
                        </span>
                    {/if}
                    {#if annotation.confidence != null}
                        {@const formattedConfidence = formatConfidence(annotation.confidence)}
                        <span class="text-xs text-muted-foreground">
                            Confidence: {formattedConfidence}
                        </span>
                    {/if}
                    {#if annotation.object_track_number != null}
                        <span class="shrink-0 font-mono text-xs opacity-80">
                            #{annotation.object_track_number}
                        </span>
                    {/if}
                </span>
            </span>
        </span>
        <div class="flex shrink-0 items-center gap-3">
            {#if $isEditingMode}
                <CopyAnnotationToSource {collectionId} {annotation} onCopied={refetch} />
                <Button
                    icon={Trash2}
                    ariaLabel="Delete classification"
                    isPending={deletingAnnotationIds.includes(annotation.sample_id)}
                    buttonProps={{
                        class: 'size-7 p-0',
                        onclick: (e) => {
                            e.stopPropagation();
                            handleDeleteAnnotation(annotation.sample_id);
                        }
                    }}
                />
            {/if}
        </div>
    </div>
{/snippet}

<Segment title="Classification">
    <div class="flex flex-col gap-3 space-y-4">
        <div class="flex flex-col gap-2">
            {#if classificationAnnotations.length === 0 && !$isEditingMode}
                <p class="text-sm text-muted-foreground" data-testid="empty-state-message">
                    {#if canEdit}
                        No classifications. Click <strong>Edit annotations</strong> to add one.
                    {:else}
                        No classifications.
                    {/if}
                </p>
            {:else if isGrouped}
                <div class="flex flex-col gap-3">
                    {#each sourceGroups as group (group.id)}
                        <SampleDetailsAnnotationSourceGroup
                            name={group.name}
                            count={group.annotations.length}
                            {sampleId}
                            initiallyOpen={isSourceGroupInitiallyOpen(
                                group.annotations,
                                seededHiddenIds,
                                annotationLabelContext.lastCreatedAnnotationId
                            )}
                            showColorMarker={colorBySource}
                        >
                            <div class="flex flex-col gap-2">
                                {#each group.annotations as annotation (annotation.sample_id)}
                                    {@render classificationRow(annotation)}
                                {/each}
                            </div>
                        </SampleDetailsAnnotationSourceGroup>
                    {/each}
                </div>
            {:else}
                {#each classificationAnnotations as annotation (annotation.sample_id)}
                    {@render classificationRow(annotation)}
                {/each}
            {/if}
            {#if $isEditingMode}
                {#each draftClassifications as draftId (draftId)}
                    <div
                        class={cn(
                            'flex w-full items-center justify-between gap-2 rounded-sm px-4 py-2 text-left',
                            'bg-card'
                        )}
                        data-annotation-id={draftId}
                    >
                        <span class="flex min-w-0 flex-1 flex-col gap-1">
                            <span class="min-w-0 text-sm font-medium">
                                <SelectList
                                    onCreate={trackClassCreatedInPicker}
                                    allowCreate={canCreateClass}
                                    {items}
                                    name="classification-label"
                                    placeholder={canCreateClass
                                        ? 'Select or create a class'
                                        : 'Select a class'}
                                    className="h-8 w-full min-w-0 px-3"
                                    contentClassName="w-full min-w-0"
                                    onSelect={async (item) => {
                                        const created = await createClassificationAnnotation(
                                            item.value
                                        );
                                        if (created) {
                                            removeDraftClassification(draftId);
                                        }
                                    }}
                                >
                                    {#snippet notFound({ inputValue })}
                                        <LabelNotFound
                                            label={inputValue}
                                            allowCreate={canCreateClass}
                                        />
                                    {/snippet}
                                </SelectList>
                            </span>
                        </span>
                        <div class="flex shrink-0 items-center gap-3">
                            <Button
                                icon={Trash2}
                                ariaLabel="Remove classification draft"
                                buttonProps={{
                                    class: 'size-7 p-0 text-muted-foreground',
                                    onclick: (e) => {
                                        e.stopPropagation();
                                        removeDraftClassification(draftId);
                                    }
                                }}
                            />
                        </div>
                    </div>
                {/each}
                <Button
                    variant="ghost"
                    ariaLabel="Add classification"
                    buttonProps={{
                        type: 'button',
                        class: 'mb-2 h-8 w-full justify-center rounded-sm bg-card px-2 py-0 text-base font-normal text-diffuse-foreground hover:bg-primary hover:text-primary-foreground',
                        onclick: addDraftClassification,
                        'data-testid': 'add-classification-button'
                    }}
                >
                    +
                </Button>
                {#if isGrouped}
                    <AnnotationTargetCaption
                        targetSource={annotationLabelContext.annotationSource ?? null}
                        blockedReason={annotationLabelContext.annotationSourceBlockedReason ?? null}
                    />
                {/if}
            {/if}
        </div>
    </div>
</Segment>
