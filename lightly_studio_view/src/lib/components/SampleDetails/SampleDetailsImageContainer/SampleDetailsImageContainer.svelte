<script lang="ts">
    import LoaderCircle from '@lucide/svelte/icons/loader-circle';
    import { AnnotationType, type AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
    import { ZoomableContainer } from '#lib/components/index.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
    import { afterNavigate } from '$app/navigation';
    import { useHideAnnotations } from '#lib/hooks/useHideAnnotations.ts';
    import SampleDetailsAnnotation from '../SampleDetailsAnnotation/SampleDetailsAnnotation.svelte';
    import SampleEraserRect from '../SampleEraserRect/SampleEraserRect.svelte';
    import SampleSegmentationMaskRect from '../SampleSegmentationMaskRect/SampleSegmentationMaskRect.svelte';
    import SampleObjectDetectionRect from '../SampleObjectDetectionRect/SampleObjectDetectionRect.svelte';
    import SampleSlicRect from '../SampleSlicRect/SampleSlicRect.svelte';
    import { select } from 'd3-selection';
    import {
        countVisibleSources,
        getLabelColor,
        isOverlayTarget,
        isTextInputTarget,
        resolveEffectiveColorBySource
    } from '#lib/utils/index.ts';
    import {
        useAnnotationCollectionsFilter,
        useCustomSourceColors,
        useDelayedFlag,
        usePolygonSave,
        useSettings,
        useStickyClassName
    } from '#lib/hooks/index.ts';
    import { applyEditedPolygons } from '#lib/services/editedPolygon.ts';
    import { PolygonEditLayer } from '#lib/components/SampleDetails/PolygonEditLayer/index.ts';
    import {
        getAddPartTarget,
        PolygonDrawLayer,
        usePolygonDraft
    } from '#lib/components/SampleDetails/PolygonDrawLayer/index.ts';
    import { throttle } from 'lodash-es';
    import BrushToolPopUp from '../BrushToolPopUp/BrushToolPopUp.svelte';
    import SlicToolPopUp from '../SlicToolPopUp/SlicToolPopUp.svelte';
    import SampleDetailsToolbar from '../SampleDetailsToolbar/SampleDetailsToolbar.svelte';
    import { getAllowedPolygonOutputs } from '../SampleDetailsToolbar/polygonOutput';
    import PolygonToolPopUp from '../PolygonToolPopUp/PolygonToolPopUp.svelte';
    import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import {
        getActiveTool,
        useSampleDetailsToolbarContext
    } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
    import { getAnnotationColors, getBoundingBox } from '#lib/components/SampleAnnotation/utils.ts';
    import { onDestroy, onMount } from 'svelte';
    import { usePendingState } from '../usePendingState';
    import { SAVE_FEEDBACK_DELAY_MS } from '../saveFeedbackDelay';
    import { useMaskEditStore } from '#lib/contexts/maskEditStore.ts';
    import { listPendingMasks } from '../applyMaskEdits';
    import { PendingMasks } from '../PendingMasks';
    import AssistedLabelingPopUps from '#lib/components/SampleDetails/AssistedLabelingPopUps/AssistedLabelingPopUps.svelte';
    import AssistedLabelingOverlays from '#lib/components/SampleDetails/AssistedLabelingOverlays/AssistedLabelingOverlays.svelte';
    import { useAssistedLabelingTools } from '#lib/hooks/useAssistedLabelingTools/index.ts';
    import {
        CROSSHAIR_TOOLS,
        canClearSelectionOnCanvasClick,
        getAnnotationHighlight,
        getDrawerLabel,
        getEditablePolygon,
        getMaskLayer,
        isPanEnabled,
        reuseUnchangedAnnotations
    } from './SampleDetailsImageContainer.helpers';
    import { getPreviewMaskOpacity } from '../previewMaskOpacity';
    import { AnnotationCardLayer } from '#lib/components/SampleDetails/AnnotationCard/index.ts';
    import { DisplayAdjustmentsPopover } from '#lib/components/DisplayAdjustmentsPopover/index.ts';

    type SampleDetailsImageContainerProps = {
        sample: {
            width: number;
            height: number;
            annotations: AnnotationView[];
            sampleId: string;
        };
        collectionId: string;
        imageUrl: string;
        hideAnnotationsIds: Set<string>;
        isResizable: boolean;
        isEraser: boolean;
        selectedAnnotationId: string | null | undefined;
        annotationLabel?: string | null | undefined;
        brushSize: number;
        annotationType: string | null | undefined;
        refetch: () => void;
        toggleAnnotationSelection: (sampleId: string) => void;
    };

    let {
        sample,
        imageUrl,
        hideAnnotationsIds,
        collectionId,
        isResizable,
        toggleAnnotationSelection,
        selectedAnnotationId = $bindable<string>(),
        annotationLabel,
        isEraser,
        refetch,
        brushSize,
        annotationType
    }: SampleDetailsImageContainerProps = $props();

    const { isEditingMode, imageBrightness, imageContrast, maskOpacity } = useGlobalStorage();
    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();
    const { collectionIdToName } = useAnnotationCollectionsFilter();
    // Same as the CSS filter `brightness(b) contrast(c)`.
    const filterSlope = $derived($imageBrightness * $imageContrast);
    const filterIntercept = $derived(0.5 - 0.5 * $imageContrast);
    const { isHidden } = useHideAnnotations();
    const { enforceColoringByClassStore, showAnnotationTextLabelsStore } = useSettings();

    let resetZoomTransform: (() => void) | undefined = $state();
    let mousePosition = $state<{ x: number; y: number } | null>(null);
    let isHoveringBoundingBox = $state(false);
    let isHoveringEditablePolygon = $state(false);
    let interactionRect: SVGRectElement | null = $state(null);
    let annotationLayer: SVGGElement | null = $state(null);
    let polygonEditGroup: SVGGElement | null = $state(null);
    let polygonEditLayer: ReturnType<typeof PolygonEditLayer> | null = $state(null);
    let polygonDrawLayer: ReturnType<typeof PolygonDrawLayer> | null = $state(null);
    const { draft: polygonDraft, isShiftHeld } = usePolygonDraft();
    const { isPending, handlePendingChange } = usePendingState();
    const isSavingIndicatorShown = useDelayedFlag(isPending, SAVE_FEEDBACK_DELAY_MS);
    const maskEditStore = useMaskEditStore();
    const isMaskEditStoreBusy = $derived($maskEditStore?.isBusy);
    // Finish and SLIC wait until the mask edits are saved.
    $effect(() =>
        handlePendingChange({ operation: 'mask-edits', isPending: $isMaskEditStoreBusy ?? false })
    );

    let sampleId = $derived(sample.sampleId);
    // Hiding sources down to one brings class colors back; source names follow the same count.
    const showSourceLabels = $derived(
        countVisibleSources(sample.annotations, hideAnnotationsIds) >= 2
    );
    const assistedLabeling = useAssistedLabelingTools(() => ({
        collectionId,
        sampleId,
        refetch
    }));
    let previousAnnotations: AnnotationView[] = [];
    const annotations = $derived.by(() => {
        previousAnnotations = reuseUnchangedAnnotations(previousAnnotations, sample.annotations);
        return previousAnnotations;
    });
    // `annotations` has the store's mask edits and deletes. Of the polygon code, only the save
    // hook reads it. The rest shows saved polygon edits before the refetch.
    const { editedPolygons, save: savePolygon } = usePolygonSave({
        getCollectionId: () => collectionId,
        getAnnotations: () => annotations,
        refetch: () => refetch()
    });
    const displayedAnnotations = $derived(applyEditedPolygons(annotations, $editedPolygons));
    const maskEdits = $derived($maskEditStore?.edits);
    const pendingMasks = $derived(listPendingMasks(annotations, $maskEdits ?? new Map()));
    // The local hidden set is the single source of truth for visibility on the
    // details page; the grid's annotation source filter only seeds it.
    const actualAnnotationsToShow = $derived.by(() => {
        return displayedAnnotations
            .filter((annotation) => !hideAnnotationsIds.has(annotation.sample_id))
            .sort((a, b) => {
                if (a.sample_id === annotationLabelContext.annotationId) return 1;
                if (b.sample_id === annotationLabelContext.annotationId) return -1;
                return 0;
            });
    });

    const colorBySource = $derived(
        resolveEffectiveColorBySource({
            multipleSourcesVisible: showSourceLabels,
            enforceColoringByClass: $enforceColoringByClassStore
        })
    );

    const stickyClass = useStickyClassName(() => collectionId);
    const drawerLabel = $derived(
        getDrawerLabel({
            isAnnotationSelected: !!selectedAnnotationId,
            contextLabel: annotationLabel,
            stickyClass: stickyClass.current
        })
    );
    const drawerCustomColor = $derived(
        drawerLabel ? $customLabelColorsStore[drawerLabel] : undefined
    );
    // Blue without a class. The 'default' class has no palette color, only a custom one.
    const drawerStrokeColor = $derived(
        drawerLabel && drawerLabel !== 'default'
            ? getLabelColor($customLabelColorsStore, drawerLabel)
            : (drawerCustomColor?.color ?? 'rgb(0, 0, 255)')
    );
    // Matches the opacity of the saved mask, see SampleAnnotation.
    const previewMaskOpacity = $derived(
        getPreviewMaskOpacity({ maskOpacity: $maskOpacity, labelAlpha: drawerCustomColor?.alpha })
    );

    $effect(() => {
        setupMouseMonitor();

        if (!$isEditingMode) {
            setIsErasing(false);
            setIsDrawing(false);
        }
    });

    const setupMouseMonitor = () => {
        if (!interactionRect) return;

        const rectSelection = select(interactionRect);

        rectSelection.on('mousemove', trackMousePosition);
    };

    const trackMousePositionOrig = (event: MouseEvent | PointerEvent) => {
        if (!interactionRect) return;

        const svgRect = interactionRect.getBoundingClientRect();
        const clientX = event.clientX;
        const clientY = event.clientY;
        const x = ((clientX - svgRect.left) / svgRect.width) * sample.width;
        const y = ((clientY - svgRect.top) / svgRect.height) * sample.height;

        mousePosition = { x, y };
    };

    const trackMousePosition = throttle(trackMousePositionOrig, 50);

    const handleGlobalPointerMove = (event: PointerEvent) => {
        trackMousePosition(event);
    };

    afterNavigate(() => {
        // Reset zoom transform when navigating to new sample
        resetZoomTransform?.();
    });

    onDestroy(() => {
        window.removeEventListener('pointermove', handleGlobalPointerMove);
    });

    onMount(() => {
        window.addEventListener('pointermove', handleGlobalPointerMove, { passive: true });
    });

    const {
        context: annotationLabelContext,
        setIsErasing,
        setIsDrawing,
        setAnnotationId,
        isAnnotationLocked
    } = useAnnotationLabelContext();
    const { context: sampleDetailsToolbarContext } = useSampleDetailsToolbarContext();
    // The edit layer draws this polygon instead of its SampleDetailsAnnotation.
    const editablePolygon = $derived(
        getEditablePolygon({
            annotations: actualAnnotationsToShow,
            selectedId: annotationLabelContext.annotationId,
            isEditingMode: $isEditingMode,
            activeTool: getActiveTool(sampleDetailsToolbarContext),
            isLocked: isAnnotationLocked
        })
    );
    const addPartTargetId = $derived(
        getAddPartTarget({
            draft: $polygonDraft,
            isShiftHeld: $isShiftHeld,
            editablePolygonId: editablePolygon?.sample_id
        })
    );
    const selectedAnnotationType = $derived(
        sample.annotations.find(
            (annotation) => annotation.sample_id === annotationLabelContext.annotationId
        )?.annotation_type
    );
    const isPolygonEditInteractive = $derived(
        !$polygonDraft && !addPartTargetId && sampleDetailsToolbarContext.status !== 'drag'
    );
    // Over the editable polygon a click edits it, so the crosshair of a drawing tool hides.
    const isEditingHoveredPolygon = $derived(isHoveringEditablePolygon && isPolygonEditInteractive);
    // The group can unmount under the pointer, and then it gets no pointerleave.
    const resetHoverOnUnmount = () => () => {
        isHoveringEditablePolygon = false;
    };
    const showsCrosshair = $derived(
        $isEditingMode &&
            CROSSHAIR_TOOLS.includes(sampleDetailsToolbarContext.status) &&
            !annotationLabelContext.isDrawing &&
            !isHoveringBoundingBox &&
            !isEditingHoveredPolygon
    );
    const isPolygonToolActive = $derived(
        getActiveTool(sampleDetailsToolbarContext) === 'polygon' &&
            sampleDetailsToolbarContext.polygon.output === 'polygon' &&
            !annotationLabelContext.isOnAnnotationDetailsView
    );
    // 'auto', because the edit layer sets the fill opacity of each part.
    const polygonColorOptions = $derived({
        colorBySource,
        collectionIdToName: $collectionIdToName,
        customLabelColors: $customLabelColorsStore,
        customSourceColors: $customSourceColorsStore,
        highlight: 'auto' as const
    });
    const editablePolygonColors = $derived(
        editablePolygon && getAnnotationColors(editablePolygon, polygonColorOptions)
    );
    // From the displayed list, so a target hidden or locked during the draft keeps its color.
    const addPartTarget = $derived(
        displayedAnnotations.find((annotation) => annotation.sample_id === addPartTargetId)
    );
    // A part takes the color of its polygon.
    const polygonDrawerColor = $derived(
        addPartTarget
            ? getAnnotationColors(addPartTarget, polygonColorOptions).colorStroke
            : drawerStrokeColor
    );
    const annotationTypeInCurrentView = $derived(
        annotationLabelContext.isOnAnnotationDetailsView
            ? sample.annotations[0]?.annotation_type
            : annotationType
    );

    const annotationDetailsBoundingBox = $derived(
        annotationLabelContext.isOnAnnotationDetailsView && sample.annotations.length > 0
            ? getBoundingBox(sample.annotations[0])
            : undefined
    );
    const annotationDetailsFocusKey = $derived(
        annotationLabelContext.isOnAnnotationDetailsView
            ? (annotationLabelContext.annotationId ?? sample.annotations[0]?.sample_id)
            : undefined
    );
    const handleCanvasClick = (event: MouseEvent) => {
        if (annotationLayer?.contains(event.target as Node)) return;
        if (polygonEditGroup?.contains(event.target as Node)) return;
        if (
            !canClearSelectionOnCanvasClick({
                isEditingMode: $isEditingMode,
                toolbarStatus: sampleDetailsToolbarContext.status,
                isOnAnnotationDetailsView: annotationLabelContext.isOnAnnotationDetailsView
            })
        )
            return;
        setAnnotationId(null);
    };
    // The only window key listener for polygons. The capture phase runs before the panel, which
    // skips the keys that a layer used. A draft takes its keys before the selected polygon.
    const handlePolygonKeyDown = (event: KeyboardEvent) => {
        if (isTextInputTarget(event.target) || isOverlayTarget(event.target)) return;
        if (polygonDrawLayer?.handleKeyDown(event) || polygonEditLayer?.handleKeyDown(event)) {
            event.preventDefault();
            event.stopImmediatePropagation();
        }
    };
    const isSegmentationType = (type: string | null | undefined) =>
        type === AnnotationType.SEGMENTATION_MASK;

    const shouldShowBrushToolPopup = $derived.by(() => {
        if (!$isEditingMode) return false;

        if (annotationLabelContext.isOnAnnotationDetailsView) {
            return (
                isSegmentationType(sample.annotations[0]?.annotation_type) &&
                sampleDetailsToolbarContext.status === 'brush'
            );
        }

        return (
            isSegmentationType(annotationTypeInCurrentView) &&
            sampleDetailsToolbarContext.status === 'brush'
        );
    });
    const maskLayer = $derived(
        getMaskLayer({
            toolbar: sampleDetailsToolbarContext,
            isSegmentation: isSegmentationType(annotationTypeInCurrentView),
            isEraser
        })
    );
    const shouldShowSlicToolPopup = $derived.by(() => {
        if (!$isEditingMode) return false;
        if (sampleDetailsToolbarContext.status !== 'slic') return false;

        if (annotationLabelContext.isOnAnnotationDetailsView) {
            return isSegmentationType(sample.annotations[0]?.annotation_type);
        }

        return true;
    });
    const shouldShowSegmentationToolInToolbar = $derived.by(() => {
        if (annotationLabelContext.isOnAnnotationDetailsView) {
            return isSegmentationType(sample.annotations[0]?.annotation_type);
        }

        return true;
    });
    const allowedPolygonOutputs = $derived(
        getAllowedPolygonOutputs({
            isOnAnnotationDetailsView: annotationLabelContext.isOnAnnotationDetailsView ?? false,
            canSegment: shouldShowSegmentationToolInToolbar
        })
    );
</script>

<svelte:window onkeydowncapture={handlePolygonKeyDown} />
<ZoomableContainer
    width={sample.width}
    height={sample.height}
    panEnabled={isPanEnabled({
        status: sampleDetailsToolbarContext.status,
        isDrawing: annotationLabelContext.isDrawing,
        isErasing: annotationLabelContext.isErasing,
        blocksPan: assistedLabeling.blocksPan
    })}
    cursor="grab"
    boundingBox={annotationDetailsBoundingBox}
    autoFocusEnabled={annotationLabelContext.isOnAnnotationDetailsView}
    autoFocusKey={annotationDetailsFocusKey}
    zoomEnabled={!annotationLabelContext.isChangingBrushSize}
    registerResetFn={(fn) => (resetZoomTransform = fn)}
    onCanvasClick={handleCanvasClick}
>
    {#snippet toolbarContent()}
        {#if $isEditingMode}
            <SampleDetailsToolbar
                {collectionId}
                showSegmentationTool={shouldShowSegmentationToolInToolbar}
                isPending={$isPending}
                {selectedAnnotationType}
            />
        {/if}
    {/snippet}
    {#snippet zoomPanelContent()}
        {#if shouldShowBrushToolPopup}
            <BrushToolPopUp {collectionId} isPending={$isPending} />
        {/if}
        {#if $isEditingMode && sampleDetailsToolbarContext.status === 'polygon'}
            <PolygonToolPopUp allowedOutputs={allowedPolygonOutputs} />
        {/if}
        {#if shouldShowSlicToolPopup}
            <SlicToolPopUp isPending={$isPending} />
        {/if}
        <AssistedLabelingPopUps {collectionId} {assistedLabeling} />
    {/snippet}
    {#snippet zoomPanelRightContent()}
        <div class="flex items-center gap-2">
            <DisplayAdjustmentsPopover />
            {#if $isSavingIndicatorShown}
                <div
                    class="pointer-events-auto inline-flex h-10 items-center justify-center gap-1.5 rounded-lg bg-muted/80 px-2.5 text-sm text-muted-foreground shadow-md backdrop-blur-sm"
                    data-testid="finish-brush-loading-indicator"
                >
                    <LoaderCircle class="size-4 animate-spin" />
                    <span>Saving</span>
                </div>
            {/if}
        </div>
    {/snippet}
    {#snippet zoomableContent({ scale })}
        <!-- SVG filter, because Safari does not scale an <img> with a CSS filter in a <foreignObject> -->
        <filter id="sample-image-filter" color-interpolation-filters="sRGB">
            <feComponentTransfer>
                <feFuncR type="linear" slope={filterSlope} intercept={filterIntercept} />
                <feFuncG type="linear" slope={filterSlope} intercept={filterIntercept} />
                <feFuncB type="linear" slope={filterSlope} intercept={filterIntercept} />
            </feComponentTransfer>
        </filter>
        <foreignObject
            x="0"
            y="0"
            width={sample.width}
            height={sample.height}
            filter="url(#sample-image-filter)"
        >
            <img src={imageUrl} alt="" draggable="false" style="height: 100%; width: 100%;" />
        </foreignObject>

        <PendingMasks {pendingMasks} width={sample.width} />
        <g bind:this={annotationLayer} class:invisible={$isHidden}>
            {#each actualAnnotationsToShow as annotation (annotation.sample_id)}
                {#if annotation.sample_id !== editablePolygon?.sample_id}
                    <!-- The SampleSegmentationMaskRect or SampleEraserRect component will render the preview while drawing a segmentation mask-->
                    <g
                        class:hidden={annotationLabelContext.isDrawing &&
                            annotation.sample_id === annotationLabelContext.annotationId}
                    >
                        <SampleDetailsAnnotation
                            {annotation}
                            {sampleId}
                            {collectionId}
                            {isResizable}
                            onAnnotationUpdated={refetch}
                            {toggleAnnotationSelection}
                            {sample}
                            {scale}
                            {colorBySource}
                            {showSourceLabels}
                            highlight={getAnnotationHighlight({
                                annotationId: annotation.sample_id,
                                selectedId: selectedAnnotationId,
                                isDrawing: annotationLabelContext.isDrawing ?? false,
                                addPartTargetId
                            })}
                        />
                    </g>
                {/if}
            {/each}
            {#if mousePosition && showsCrosshair}
                <!-- Horizontal crosshair line -->
                <line
                    x1="0"
                    y1={mousePosition.y}
                    x2={sample.width}
                    y2={mousePosition.y}
                    stroke={polygonDrawerColor}
                    stroke-width="1"
                    vector-effect="non-scaling-stroke"
                    stroke-dasharray="5,5"
                    opacity="0.6"
                    data-testid="crosshair-line"
                />
                <!-- Vertical crosshair line -->
                <line
                    x1={mousePosition.x}
                    y1="0"
                    x2={mousePosition.x}
                    y2={sample.height}
                    stroke={polygonDrawerColor}
                    stroke-width="1"
                    vector-effect="non-scaling-stroke"
                    stroke-dasharray="5,5"
                    opacity="0.6"
                    data-testid="crosshair-line"
                />
            {/if}
        </g>
        {#if $isEditingMode}
            {#if maskLayer?.mode === 'eraser'}
                <SampleEraserRect
                    bind:interactionRect
                    {collectionId}
                    {brushSize}
                    {sample}
                    {mousePosition}
                    {drawerStrokeColor}
                    previewOpacity={previewMaskOpacity}
                />
            {:else if maskLayer?.mode === 'brush'}
                <SampleSegmentationMaskRect
                    bind:interactionRect
                    {mousePosition}
                    {collectionId}
                    {brushSize}
                    {sampleId}
                    shape={maskLayer.shape}
                    {scale}
                    isPanning={sampleDetailsToolbarContext.status === 'drag'}
                    {drawerStrokeColor}
                    previewOpacity={previewMaskOpacity}
                    {sample}
                    annotationType={annotationTypeInCurrentView}
                />
            {:else if sampleDetailsToolbarContext.status === 'slic' && shouldShowSlicToolPopup}
                <SampleSlicRect
                    bind:interactionRect
                    {sample}
                    {collectionId}
                    {drawerStrokeColor}
                    {imageUrl}
                />
            {:else if sampleDetailsToolbarContext.status === 'bounding-box' && !annotationLabelContext.isOnAnnotationDetailsView && annotationTypeInCurrentView == AnnotationType.OBJECT_DETECTION}
                <SampleObjectDetectionRect
                    bind:interactionRect
                    bind:hoverbbox={isHoveringBoundingBox}
                    {sample}
                    {sampleId}
                    {collectionId}
                    {drawerStrokeColor}
                    {refetch}
                    onCreateBoundingBoxPendingChange={handlePendingChange}
                />
            {:else if isPolygonToolActive}
                <PolygonDrawLayer
                    bind:this={polygonDrawLayer}
                    bind:interactionRect
                    {sample}
                    {sampleId}
                    {collectionId}
                    {scale}
                    drawerStrokeColor={polygonDrawerColor}
                    {addPartTargetId}
                    annotations={displayedAnnotations}
                    save={savePolygon}
                    {refetch}
                    isPanning={sampleDetailsToolbarContext.status === 'drag'}
                    onCreatePendingChange={handlePendingChange}
                />
            {:else if assistedLabeling.activeTool}
                <AssistedLabelingOverlays
                    bind:interactionRect
                    {sample}
                    visibleAnnotations={actualAnnotationsToShow}
                    {scale}
                    {assistedLabeling}
                />
            {/if}
        {/if}
        <!-- After the tool layers, so that it is above each interaction rect. -->
        {#if editablePolygon && editablePolygonColors}
            <g
                bind:this={polygonEditGroup}
                class:invisible={$isHidden}
                role="presentation"
                onpointerenter={() => (isHoveringEditablePolygon = true)}
                onpointerleave={() => (isHoveringEditablePolygon = false)}
                {@attach resetHoverOnUnmount}
            >
                <!-- One layer per annotation, so that a selection never carries over. -->
                {#key editablePolygon.sample_id}
                    <PolygonEditLayer
                        bind:this={polygonEditLayer}
                        annotation={editablePolygon}
                        {collectionId}
                        {scale}
                        bounds={sample}
                        colorStroke={editablePolygonColors.colorStroke}
                        colorFill={editablePolygonColors.colorFill}
                        customAlpha={editablePolygonColors.customAlpha}
                        colorText={editablePolygonColors.colorText}
                        save={savePolygon}
                        {refetch}
                        isInteractive={isPolygonEditInteractive}
                        showLabel={$showAnnotationTextLabelsStore || showSourceLabels}
                    />
                {/key}
            </g>
        {/if}
    {/snippet}
</ZoomableContainer>
<AnnotationCardLayer
    {collectionId}
    annotations={actualAnnotationsToShow}
    {selectedAnnotationId}
    {refetch}
    getLayer={() => annotationLayer}
    {colorBySource}
/>

<style>
    .hidden {
        visibility: hidden;
        pointer-events: none;
    }
</style>
