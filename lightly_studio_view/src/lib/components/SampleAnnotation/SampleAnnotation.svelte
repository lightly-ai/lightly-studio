<script lang="ts">
    import { untrack } from 'svelte';
    import {
        SampleAnnotationBox,
        SampleAnnotationLabel,
        SampleAnnotationPolygon,
        SampleAnnotationSegmentationRLE
    } from '#lib/components/index.ts';
    import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
    import { useCustomSourceColors } from '#lib/hooks/index.ts';
    import { IMAGE_ADJUSTMENT_DEFAULTS } from '#lib/constants.ts';
    import { useAnnotationCollectionsFilter } from '#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts';
    import { isPolygonAnnotation, type Annotation } from '#lib/services/types.ts';
    import type { BoundingBox } from '#lib/types.ts';
    import { getConstrainedCoordinates } from '#lib/utils/getConstrainedCoordinates.ts';
    import ResizableRectangle from '../ResizableRectangle/ResizableRectangle.svelte';
    import { getAnnotationColors, getBoundingBox, rleToSvgPath } from './utils';

    const {
        annotation,
        imageWidth,
        showLabel = false,
        showBoundingBox = true,
        isResizable = false,
        scale = 1,
        constraintBox,
        onBoundingBoxChanged,
        onDragStart,
        onDragStop,
        highlight = 'auto',
        prerenderedDataUrl,
        prerenderedHeight,
        colorBySource,
        isSelectable = false,
        maskOpacity = IMAGE_ADJUSTMENT_DEFAULTS.maskOpacity
    }: {
        annotation: Annotation;
        showLabel?: boolean;
        showBoundingBox?: boolean;
        imageWidth: number;
        isResizable?: boolean;
        scale?: number;
        constraintBox?: BoundingBox;
        onBoundingBoxChanged?: (newBbox: BoundingBox) => void;
        // A move or resize of the box starts or stops.
        onDragStart?: () => void;
        onDragStop?: () => void;
        highlight?: 'active' | 'disabled' | 'auto';
        prerenderedDataUrl?: string;
        prerenderedHeight?: number;
        // Overrides when to color by annotation source instead of by label. When
        // undefined, falls back to the global rule (2+ sources selected in the grid).
        colorBySource?: boolean;
        // Renders a click target shaped like the mask when its bounding box is hidden.
        // Only set it inside a selectable parent, so other overlays stay click-through.
        isSelectable?: boolean;
        // Opacity of the segmentation mask before the custom label alpha is applied.
        maskOpacity?: number;
    } = $props();

    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();
    const { multipleSourcesVisible, collectionIdToName } = useAnnotationCollectionsFilter();

    const label = $derived(annotation.annotation_label.annotation_label_name);
    const { colorText, colorStroke, colorFill, customAlpha } = $derived(
        getAnnotationColors(annotation, {
            colorBySource: colorBySource ?? $multipleSourcesVisible,
            collectionIdToName: $collectionIdToName,
            customLabelColors: $customLabelColorsStore,
            customSourceColors: $customSourceColorsStore,
            highlight
        })
    );

    const segmentationMask = $derived(annotation?.segmentation_details?.segmentation_mask);
    const polygons = $derived(
        isPolygonAnnotation(annotation) ? annotation.polygon_details.polygons : undefined
    );

    const annotationId = $derived(annotation.sample_id);

    const maskImageOpacity = $derived.by(() => {
        if (highlight === 'disabled') {
            return 0.25 * maskOpacity;
        }

        const alpha = customAlpha ?? 1.0;
        return alpha * maskOpacity;
    });

    // Do not fill the bounding box if the annotation contains a segmentation mask.
    const boundingBoxOpacity = $derived(segmentationMask ? 0 : (customAlpha ?? 1.0) * 0.4);

    let boundingBox = $state<BoundingBox>(untrack(() => getBoundingBox(annotation)));

    const onResize = (newBbox: BoundingBox) => {
        boundingBox = constraintBox
            ? getConstrainedCoordinates(newBbox, constraintBox, false)
            : newBbox;
    };

    const onMove = (newBbox: BoundingBox) => {
        boundingBox = constraintBox
            ? getConstrainedCoordinates(newBbox, constraintBox, true)
            : newBbox;
    };

    const onBboxCommit = (newBbox: BoundingBox) => {
        const finalBbox = constraintBox
            ? getConstrainedCoordinates(newBbox, constraintBox, true)
            : newBbox;
        boundingBox = finalBbox;
        onBoundingBoxChanged?.(finalBbox);
    };
    const bbox: [number, number, number, number] = $derived([
        boundingBox.x,
        boundingBox.y,
        boundingBox.width,
        boundingBox.height
    ]);

    const maskHitPath = $derived(
        isSelectable && !showBoundingBox && segmentationMask
            ? rleToSvgPath(segmentationMask, imageWidth)
            : undefined
    );

    const showAnnotationLabel = $derived(
        showLabel &&
            (highlight === 'auto' || highlight === 'active') &&
            (annotation.annotation_type !== 'segmentation_mask' || showBoundingBox)
    );
</script>

<g data-annotation-label={label} data-testid="sample-annotation" data-annotation-id={annotationId}>
    {#if showAnnotationLabel}
        <SampleAnnotationLabel
            coordinates={[boundingBox.x, boundingBox.y]}
            {colorText}
            {label}
            trackId={annotation.object_track_number}
            confidence={annotation.confidence}
        />
    {/if}

    {#if segmentationMask}
        <SampleAnnotationSegmentationRLE
            segmentation={segmentationMask}
            width={imageWidth}
            {colorFill}
            opacity={maskImageOpacity}
            {prerenderedDataUrl}
            {prerenderedHeight}
        />
    {/if}

    {#if polygons}
        <SampleAnnotationPolygon
            {polygons}
            {label}
            {colorStroke}
            {colorFill}
            opacity={boundingBoxOpacity}
        />
    {:else if showBoundingBox}
        <!--Disable resizable rectangle for segmentation masks since we don’t support it yet.-->
        {#if isResizable && constraintBox && !segmentationMask}
            <ResizableRectangle
                bind:bbox={boundingBox}
                {colorStroke}
                {colorFill}
                opacity={boundingBoxOpacity}
                {scale}
                {onResize}
                {onMove}
                {onDragStart}
                {onDragStop}
                {onBboxCommit}
            />
        {:else}
            <SampleAnnotationBox
                {bbox}
                {annotationId}
                {label}
                {colorStroke}
                {colorFill}
                opacity={boundingBoxOpacity}
            />
        {/if}
    {:else if maskHitPath}
        <path
            d={maskHitPath}
            fill="transparent"
            pointer-events="visibleFill"
            data-testid="annotation_mask_hit_area"
        />
    {/if}
</g>
