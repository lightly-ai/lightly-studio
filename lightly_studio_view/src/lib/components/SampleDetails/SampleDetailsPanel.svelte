<script lang="ts">
    import { afterNavigate } from '$app/navigation';
    import { page } from '$app/state';
    import {
        Card,
        CardContent,
        SampleDetailsSidePanel,
        SidePanelToggleButton
    } from '#lib/components/index.ts';
    import BreadcrumbHeaderActions from './BreadcrumbHeaderActions/BreadcrumbHeaderActions.svelte';
    import Separator from '#lib/components/ui/separator/separator.svelte';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { useHideAnnotations } from '#lib/hooks/useHideAnnotations.ts';
    import { untrack, type Snippet } from 'svelte';
    import { get } from 'svelte/store';

    import { cn } from '#lib/utils/shadcn.ts';
    import { getAnnotations } from '../SampleAnnotation/utils';
    import Spinner from '../Spinner/Spinner.svelte';
    import {
        AnnotationType,
        type AnnotationView,
        type CaptionView,
        type CollectionViewWithCount,
        type TagTable
    } from '#lib/api/lightly_studio_local/index.ts';
    import SampleDetailsSelectableBox from './SampleDetailsSelectableBox/SampleDetailsSelectableBox.svelte';
    import SampleDetailsImageContainer from './SampleDetailsImageContainer/SampleDetailsImageContainer.svelte';
    import { createAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import { DEFAULT_BRUSH_SIZE } from '#lib/contexts/brushSize.ts';
    import {
        createSampleDetailsToolbarContext,
        getActiveTool,
        isAssistedLabelingStatus,
        useSampleDetailsToolbarContext
    } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
    import { useAnnotationSelection } from '#lib/hooks/useAnnotationSelection/useAnnotationSelection.ts';
    import { useAnnotationTarget, useDeleteAnnotationWithUndo } from '#lib/hooks/index.ts';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import { isDeleteKey, isOverlayTarget, isTextInputTarget } from '#lib/utils/index.ts';
    import type { AnnotationsCache } from '#lib/services/maskEditStore/index.ts';
    import { provideMaskEditStore } from './provideMaskEditStore';
    import { useWaitForMaskEdits } from './useWaitForMaskEdits';
    import { applyMaskEdits } from './applyMaskEdits';

    const {
        sampleId,
        collectionId,
        children,
        sampleURL,
        refetch,
        handleEscape,
        sample,
        annotationsCache,
        metadataValue,
        notice,
        sidePanelHeader,
        breadcrumb,
        headerActions,
        sidePanelItem,
        isOnAnnotationDetailsView = false,
        selectableBox,
        dataTestId
    }: {
        sampleId: string;
        collectionId: string;
        sampleURL: string;
        sample: {
            width: number;
            height: number;
            annotations?: AnnotationView[];
            captions?: CaptionView[];
            tags?: TagTable[];
            sample_id: string;
        };
        /** The cache of the query that gives `sample`. A new cache gets a new mask edit store. */
        annotationsCache: AnnotationsCache;
        refetch: () => void;
        handleEscape: () => void;
        children?: Snippet;
        metadataValue?: Snippet;
        /** Between the header and the sample. */
        notice?: Snippet;
        sidePanelHeader?: Snippet;
        sidePanelItem?: Snippet;
        breadcrumb: Snippet<[{ collection: CollectionViewWithCount }]>;
        headerActions?: Snippet;
        selectableBox?: Snippet;
        dataTestId?: string;
        isOnAnnotationDetailsView?: boolean;
    } = $props();

    const {
        toggleSampleSelection,
        clearReversibleActions,
        lastAnnotationBrushDiameter,
        toggleSampleAnnotationCropSelection,
        isSampleDetailsSidePanelCollapsed,
        openSampleDetailsSidePanel
    } = useGlobalStorage();

    const { handleKeyEvent } = useHideAnnotations();
    const { isEditingMode } = useGlobalStorage();

    // Annotation details must use the first annotation from sample.annotations.
    // isOnAnnotationDetailsView is re-synced via $effect when the prop changes.
    const annotationLabelContext = createAnnotationLabelContext(
        untrack(() => ({
            isOnAnnotationDetailsView,
            annotationId: isOnAnnotationDetailsView ? sample.annotations![0].sample_id : null
        }))
    );
    $effect(() => {
        annotationLabelContext.isOnAnnotationDetailsView = isOnAnnotationDetailsView;
    });
    // Locks apply to one sample. The panel stays mounted when the next sample is in the cache.
    $effect(() => {
        void sampleId;
        annotationLabelContext.lockedAnnotationIds = new Set();
    });
    createSampleDetailsToolbarContext();
    const maskEditStore = provideMaskEditStore({
        getAnnotationsCache: () => annotationsCache,
        getSample: () => sample,
        getCollectionId: () => collectionId,
        getDatasetId: () => page.params.dataset_id!
    });
    useWaitForMaskEdits(() => get(maskEditStore));
    const maskEdits = $derived($maskEditStore.edits);
    // The image view, the cards, a move and the Delete key show the current masks, not the cache.
    const editedAnnotations = $derived(applyMaskEdits(sample.annotations ?? [], $maskEdits));

    const {
        context: sampleDetailsToolbarContext,
        setStatus,
        setBrushSize
    } = useSampleDetailsToolbarContext();

    const { selectAnnotation } = useAnnotationSelection();

    const { user } = useAuth();
    const canEdit = $derived(hasMinimumRole(user?.role, 'labeler'));
    const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => collectionId);

    let isPanModeEnabled = $state(false);

    let annotationsIdsToHide = $state<Set<string>>(new Set());
    // Always mounted, also without the Annotations panel, so drawing is always guarded.
    useAnnotationTarget({
        getCollectionId: () => collectionId,
        getAnnotations: () => sample?.annotations ?? [],
        getHiddenIds: () => annotationsIdsToHide
    });
    let previousAnnotationType: AnnotationType | null | undefined;
    // Handle keyboard events
    const handleKeyDownEvent = (event: KeyboardEvent) => {
        // Typing in a field, an overlay or the notice must not trigger the shortcuts behind it.
        if (isTextInputTarget(event.target) || isOverlayTarget(event.target)) return;

        switch (event.key) {
            case 'Escape':
                if ($isEditingMode) {
                    if (
                        annotationLabelContext.annotationType ||
                        isAssistedLabelingStatus(sampleDetailsToolbarContext.status)
                    ) {
                        setStatus('cursor');
                    }
                } else {
                    handleEscape();
                }
                break;
            case ' ':
                handleSpaceKeyDown(event);
                break;
            case 'Delete':
            case 'Backspace':
                handleDeleteKeyDown(event);
                break;
        }

        // Always pass to the hide annotations handler
        handleKeyEvent(event);
    };

    // The assisted labeling tools keep their own pending state, also during a Space pan, so
    // Delete stays off there. A stroke, a move or a resize in progress keeps its annotation.
    const activeTool = $derived(getActiveTool(sampleDetailsToolbarContext));
    const canDeleteAnnotation = $derived(
        $isEditingMode &&
            canEdit &&
            !annotationLabelContext.isOnAnnotationDetailsView &&
            !annotationLabelContext.isDrawing &&
            !annotationLabelContext.isMovingAnnotation &&
            (activeTool === undefined || !isAssistedLabelingStatus(activeTool))
    );

    /** Delete or Backspace deletes the selected annotation while editing. */
    const handleDeleteKeyDown = async (event: KeyboardEvent) => {
        // The polygon edit layer used the key.
        if (event.defaultPrevented) return;
        if (!isDeleteKey(event) || !canDeleteAnnotation) return;
        const annotationId = annotationLabelContext.annotationId;
        const annotation = editedAnnotations.find((a) => a.sample_id === annotationId);
        if (!annotation) return;

        event.preventDefault();
        const isDeleted = await deleteWithUndo(annotation, refetch);
        if (isDeleted && annotationLabelContext.annotationId === annotationId) {
            annotationLabelContext.annotationId = null;
        }
    };

    /** Space toggles the selection, or starts pan mode while editing. */
    const handleSpaceKeyDown = (event: KeyboardEvent) => {
        // Opted-out buttons, such as the display adjustments trigger, open on Space natively.
        if (
            event.target instanceof HTMLElement &&
            event.target.closest('[data-ignore-space-shortcut]')
        )
            return;

        // Space would scroll the page.
        event.preventDefault();
        event.stopPropagation();

        if ($isEditingMode) {
            if (!isPanModeEnabled) {
                previousAnnotationType = annotationLabelContext.annotationType;
                sampleDetailsToolbarContext.panFrom = sampleDetailsToolbarContext.status;
                sampleDetailsToolbarContext.status = 'drag';
                annotationLabelContext.annotationType = null;
            }
            isPanModeEnabled = true;
            return;
        }

        if (isOnAnnotationDetailsView) {
            toggleSampleAnnotationCropSelection(collectionId, sample.annotations![0].sample_id);
            return;
        }

        toggleSampleSelection(sampleId, collectionId);
    };

    const handleKeyUpEvent = (event: KeyboardEvent) => {
        // Restore only if a keydown started pan mode.
        if (event.key === ' ' && isPanModeEnabled) {
            isPanModeEnabled = false;
            sampleDetailsToolbarContext.status = sampleDetailsToolbarContext.panFrom ?? 'cursor';
            sampleDetailsToolbarContext.panFrom = undefined;
            annotationLabelContext.annotationType = previousAnnotationType;
        }
        handleKeyEvent(event);
    };

    afterNavigate(() => {
        annotationLabelContext.annotationId = undefined;
        annotationLabelContext.lastCreatedAnnotationId = undefined;
        clearReversibleActions();
    });

    $effect(() => {
        if (!isOnAnnotationDetailsView) return;

        // During refetches, annotations can be temporarily empty.
        // Keep the current selection stable to avoid tool/focus resets.
        const annotationId = sample.annotations?.[0]?.sample_id;
        if (!annotationId) return;

        if (annotationLabelContext.annotationId !== annotationId) {
            annotationLabelContext.annotationId = annotationId;
        }
    });

    const toggleAnnotationSelection = (annotationId: string) => {
        if (
            isPanModeEnabled ||
            sampleDetailsToolbarContext.status === 'drag' ||
            isOnAnnotationDetailsView
        )
            return;
        selectAnnotation({
            annotationId,
            annotations: sample.annotations ?? []
        });
    };

    let annotationsToShow = $derived(getAnnotations(editedAnnotations));

    const datasetCollection = $derived(page.data.collection);

    const isResizable = $derived(
        $isEditingMode && !isPanModeEnabled && sampleDetailsToolbarContext.status !== 'drag'
    );

    let annotationType = $derived<string | null | undefined>(annotationLabelContext.annotationType);
    let isEraser = $derived(
        sampleDetailsToolbarContext.brush.mode === 'eraser' &&
            annotationType === AnnotationType.SEGMENTATION_MASK
    );
    // Restore the brush size saved for the collection, or the default when none is saved.
    // Later saves must not re-run this.
    $effect(() => {
        const savedBrushSize = untrack(() => $lastAnnotationBrushDiameter)[collectionId];
        setBrushSize(savedBrushSize ?? DEFAULT_BRUSH_SIZE);
    });

    $effect(() => {
        if ($isEditingMode) return;
        setStatus('cursor');
        sampleDetailsToolbarContext.brush.mode = 'brush';
        annotationLabelContext.lastCreatedAnnotationId = undefined;
        // A running pan would restore its tool on the Space release and open the next edit
        // session with it.
        if (untrack(() => isPanModeEnabled)) {
            isPanModeEnabled = false;
            sampleDetailsToolbarContext.panFrom = undefined;
        }
    });

    $effect(() => {
        const annotations = sample.annotations;
        if (!isOnAnnotationDetailsView || !annotations?.length) return;

        const currentAnnotationType = annotations[0].annotation_type;
        annotationLabelContext.annotationType = currentAnnotationType;

        // If user navigates from mask editing to a non-segmentation annotation,
        // force toolbar state back to a safe default.
        if (currentAnnotationType !== AnnotationType.SEGMENTATION_MASK) {
            sampleDetailsToolbarContext.status = 'cursor';
            sampleDetailsToolbarContext.brush.mode = 'brush';
        }
    });

    // Auto-open the side panel when an annotation is created while collapsed.
    $effect(() => {
        if (annotationLabelContext.lastCreatedAnnotationId) {
            openSampleDetailsSidePanel();
        }
    });
</script>

{#if sample}
    <div class="flex h-full w-full flex-col space-y-4" data-testid={dataTestId}>
        <div class="flex w-full items-center justify-between">
            {#if datasetCollection}
                {@render breadcrumb({ collection: datasetCollection })}
            {/if}
            <div class="flex items-center gap-1">
                {@render headerActions?.()}
                <BreadcrumbHeaderActions {collectionId} />
                <SidePanelToggleButton />
            </div>
        </div>
        <Separator class="bg-border-hard" />
        {#if notice}
            <!-- Hidden when the slot renders nothing, so it adds no gap. -->
            <div class="empty:hidden" data-ignore-shortcuts>
                {@render notice()}
            </div>
        {/if}

        <div class="flex min-h-0 flex-1 gap-4">
            <div class="flex-1">
                <Card className="h-full">
                    <CardContent className="h-full">
                        <div class="h-full w-full overflow-hidden">
                            <div class="sample relative h-full w-full">
                                {#if selectableBox}
                                    {@render selectableBox()}
                                {:else}
                                    <SampleDetailsSelectableBox {sampleId} {collectionId} />
                                {/if}

                                {#if children}
                                    {@render children()}
                                {/if}
                                <SampleDetailsImageContainer
                                    sample={{
                                        ...sample,
                                        sampleId,
                                        annotations: annotationsToShow
                                    }}
                                    {collectionId}
                                    imageUrl={sampleURL}
                                    hideAnnotationsIds={annotationsIdsToHide}
                                    {isResizable}
                                    {isEraser}
                                    selectedAnnotationId={annotationLabelContext?.annotationId}
                                    annotationLabel={annotationLabelContext.annotationLabel}
                                    brushSize={sampleDetailsToolbarContext.brush.size}
                                    {refetch}
                                    {annotationType}
                                    {toggleAnnotationSelection}
                                />
                            </div>
                        </div>
                    </CardContent>
                </Card>
            </div>
            <div
                class={cn(
                    'relative w-[375px]',
                    $isSampleDetailsSidePanelCollapsed ? 'hidden' : 'flex'
                )}
            >
                {#if sidePanelItem}
                    {@render sidePanelItem()}
                {:else}
                    <SampleDetailsSidePanel
                        bind:annotationsIdsToHide
                        sample={{ ...sample, annotations: editedAnnotations }}
                        onUpdate={refetch}
                        {collectionId}
                        {isPanModeEnabled}
                        header={sidePanelHeader}
                    >
                        {#snippet metadataItem()}
                            {#if metadataValue}
                                {@render metadataValue()}
                            {/if}
                        {/snippet}
                    </SampleDetailsSidePanel>
                {/if}
            </div>
        </div>
    </div>
{:else}
    <div data-testid="sample-details-loading">
        <Spinner />
    </div>
{/if}

<svelte:window onkeydown={handleKeyDownEvent} onkeyup={handleKeyUpEvent} />
