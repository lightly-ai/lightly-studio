<script lang="ts">
    import { page } from '$app/state';
    import { onDestroy, untrack } from 'svelte';
    import { toast } from 'svelte-sonner';
    import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
    import { getImageCoordsFromMouse } from '#lib/components/SampleAnnotation/utils.ts';
    import parseColor from '#lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor.ts';
    import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
    import { useAnnotationDeleteNavigation } from '#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts';
    import { getBrushCursor, useSegmentationMaskPreview } from '#lib/hooks/index.ts';
    import type { PixelMask } from '#lib/services/maskEditStore/index.ts';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import {
        keepsStroke,
        useCommitMaskStroke,
        type SelectionState,
        type StrokeHandle
    } from '../useCommitMaskStroke';

    type Props = {
        sample: {
            width: number;
            height: number;
            annotations: AnnotationView[];
        };
        interactionRect?: SVGRectElement | null;
        mousePosition: { x: number; y: number } | null;
        collectionId: string;
        brushSize: number;
        drawerStrokeColor: string;
        previewOpacity: number;
    };

    let {
        sample,
        interactionRect = $bindable<SVGRectElement>(),
        mousePosition,
        collectionId,
        brushSize,
        drawerStrokeColor,
        previewOpacity
    }: Props = $props();

    const {
        context: annotationLabelContext,
        setIsDrawing,
        setAnnotationId
    } = useAnnotationLabelContext();

    // An eraser stroke always has a target, so it never asks for a class.
    const commitStroke = useCommitMaskStroke({
        getCollectionId: () => collectionId,
        requestLabel: () => Promise.resolve(null)
    });

    let lastBrushPoint = $state<{ x: number; y: number } | null>(null);
    let previewCanvas = $state<HTMLCanvasElement | null>(null);
    let isPreviewVisible = $state(false);
    // Set by a pointer down on this layer. Other layers also set the shared isDrawing flag.
    let activeStroke: { annotationId: string; handle: StrokeHandle } | null = null;

    const brushCursor = $derived(
        mousePosition ? getBrushCursor(mousePosition, brushSize, sample) : null
    );

    // Parse the color once and cache it for direct mask rendering.
    const parsedColor = $derived(parseColor(drawerStrokeColor));

    // Hook owns mask drawing + preview composition.
    const previewApi = useSegmentationMaskPreview({
        onPreviewVisibilityChange: (visible) => {
            isPreviewVisible = visible;
        }
    });

    $effect(() => {
        previewApi.setPreviewCanvas(previewCanvas);
    });

    onDestroy(() => {
        setIsDrawing(false);
        previewApi.destroy();
    });

    const resetPreviewState = () => {
        setIsDrawing(false);
        lastBrushPoint = null;
        previewApi.cancelScheduledPreviewCompose();
        previewApi.clearPreview();
        isPreviewVisible = false;
    };

    const cancelStroke = () => {
        activeStroke = null;
        resetPreviewState();
    };

    $effect(() => {
        // Each reload reruns the check, so a stroke on a deleted annotation ends.
        void sample.annotations;
        const selection: SelectionState = {
            annotationId: annotationLabelContext.annotationId ?? null,
            lastCreatedAnnotationId: annotationLabelContext.lastCreatedAnnotationId
        };
        untrack(() => {
            if (
                !activeStroke ||
                !keepsStroke(activeStroke.annotationId, selection, commitStroke.currentMask)
            ) {
                cancelStroke();
            }
        });
    });

    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type ?? page.data.collectionType);
    const currentAnnotationId = $derived(
        annotationLabelContext.annotationId ?? sample.annotations[0]?.sample_id ?? ''
    );

    const { gotoNextAnnotation } = useAnnotationDeleteNavigation(() => ({
        annotationId: currentAnnotationId,
        collectionId,
        datasetId,
        collectionType,
        enabled: Boolean(annotationLabelContext.isOnAnnotationDetailsView && currentAnnotationId)
    }));

    const leaveDeletedAnnotation = (openAnnotationId?: string) => {
        toast.success('Annotation deleted successfully');
        if (annotationLabelContext.isOnAnnotationDetailsView) {
            if (page.params.annotationId === openAnnotationId) gotoNextAnnotation();
        } else {
            setAnnotationId(null);
        }
    };

    // The store shows the toasts of an invalid or failed stroke.
    const commitErase = async (pixels: PixelMask, handle: StrokeHandle, annotationId: string) => {
        const openAnnotationId = page.params.annotationId;
        const outcome = await commitStroke.commit(
            { tool: 'eraser', mode: 'remove', pixels },
            handle,
            annotationId
        );
        if (outcome?.kind === 'deleted') leaveDeletedAnnotation(openAnnotationId);
    };

    const releasePointerCapture = (e: PointerEvent) => {
        const pointerTarget = e.currentTarget as Element | null;
        pointerTarget?.releasePointerCapture?.(e.pointerId);
    };

    const handleStrokeComplete = (e: PointerEvent) => {
        releasePointerCapture(e);
        // The canvas holds no stroke without a pointer down on this layer.
        if (!activeStroke) return;

        const { annotationId, handle } = activeStroke;
        const pixels = previewApi.toStrokeMaskFromCanvas(sample.width, sample.height);
        cancelStroke();
        if (!pixels) return;

        void commitErase(pixels, handle, annotationId);
    };

    const handleStrokeCancel = (e: PointerEvent) => {
        releasePointerCapture(e);
        cancelStroke();
    };

    const handleStrokeStart = (e: PointerEvent) => {
        const annotationId = annotationLabelContext.annotationId;
        if (!annotationId) {
            toast.error('No annotation selected for erasing');
            return;
        }

        const mask = commitStroke.currentMask(annotationId);
        if (!mask) {
            toast.error('No segmentation mask to erase');
            return;
        }

        const point = getImageCoordsFromMouse(e, interactionRect, sample.width, sample.height);
        if (!point) return;

        activeStroke = { annotationId, handle: commitStroke.begin() };
        setIsDrawing(true);
        lastBrushPoint = point;
        isPreviewVisible = false;
        previewApi.cancelScheduledPreviewCompose();
        previewApi.drawMaskToCanvas(mask, sample.width, sample.height);
        previewApi.drawBrushDot({
            point,
            brushSize,
            width: sample.width,
            height: sample.height,
            compositeOperation: 'destination-out'
        });
        previewApi.schedulePreviewCompose({
            width: sample.width,
            height: sample.height,
            color: parsedColor,
            isDrawing: Boolean(annotationLabelContext.isDrawing)
        });
    };
</script>

{#if brushCursor?.type === 'outline'}
    <path
        d={brushCursor.path}
        fill="rgba(255, 255, 255, 0.15)"
        stroke="white"
        stroke-width="1"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{:else if brushCursor?.type === 'circle'}
    <circle
        cx={brushCursor.center.x}
        cy={brushCursor.center.y}
        r={brushCursor.radius}
        fill="rgba(255, 255, 255, 0.15)"
        stroke="white"
        stroke-width="1"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{/if}
<foreignObject
    x="0"
    y="0"
    width={sample.width}
    height={sample.height}
    opacity={previewOpacity}
    class:previewHidden={!isPreviewVisible}
>
    <canvas
        bind:this={previewCanvas}
        width={sample.width}
        height={sample.height}
        style="width: 100%; height: 100%; pointer-events: none;"
    ></canvas>
</foreignObject>

<SampleAnnotationRect
    bind:interactionRect
    {sample}
    cursor="crosshair"
    onpointerdown={(e) => {
        e.currentTarget?.setPointerCapture?.(e.pointerId);
        handleStrokeStart(e);
    }}
    onpointermove={(e) => {
        if (!activeStroke) return;

        const point = getImageCoordsFromMouse(e, interactionRect, sample.width, sample.height);
        if (!point) return;

        previewApi.drawBrushLine({
            from: lastBrushPoint ?? point,
            to: point,
            brushSize,
            width: sample.width,
            height: sample.height,
            compositeOperation: 'destination-out'
        });

        lastBrushPoint = point;
        previewApi.schedulePreviewCompose({
            width: sample.width,
            height: sample.height,
            color: parsedColor,
            isDrawing: Boolean(annotationLabelContext.isDrawing)
        });
    }}
    onpointerup={handleStrokeComplete}
    onpointercancel={handleStrokeCancel}
/>

<style>
    .previewHidden {
        visibility: hidden;
    }
</style>
