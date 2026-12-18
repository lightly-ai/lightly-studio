<script lang="ts">
    import { onDestroy } from 'svelte';
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { getImageCoordsFromMouse } from '$lib/components/SampleAnnotation/utils';
    import { withAlpha } from '$lib/utils';
    import parseColor from '$lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor';
    import {
        useSelectClassDialog,
        useSegmentationMaskPreview,
        getBrushCursor,
        useAnnotationLabels,
        useAnnotationLabelContext
    } from '$lib/hooks';
    import { page } from '$app/state';
    import { usePostHog } from '$lib/hooks';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import SelectClassDialog from '$lib/components/SelectClassDialog/SelectClassDialog.svelte';
    import { useCommitMaskStroke, type StrokeHandle } from '../useCommitMaskStroke';

    type SampleSegmentationMaskRectProps = {
        sample: {
            width: number;
            height: number;
            annotations: AnnotationView[];
        };
        interactionRect?: SVGRectElement | undefined | null;
        mousePosition: { x: number; y: number } | null;
        collectionId: string;
        brushSize: number;
        drawerStrokeColor: string;
        previewOpacity: number;
        annotationLabel?: string | null | undefined;
        annotationType?: string | null | undefined;
    };

    let {
        sample,
        interactionRect = $bindable<SVGRectElement>(),
        collectionId,
        brushSize,
        drawerStrokeColor,
        previewOpacity,
        mousePosition
    }: SampleSegmentationMaskRectProps = $props();

    const {
        context: annotationLabelContext,
        setIsDrawing,
        setAnnotationId
    } = useAnnotationLabelContext();

    const { trackEvent } = usePostHog();
    let drawStartFired = false;

    const labels = useAnnotationLabels(() => ({ collectionId }));

    const activeAnnotationId = $derived.by(() => {
        if (annotationLabelContext.annotationId) return annotationLabelContext.annotationId;

        if (annotationLabelContext.isOnAnnotationDetailsView) {
            return sample.annotations[0]?.sample_id ?? null;
        }

        return null;
    });

    const {
        open: selectClassDialogOpen,
        requestLabel,
        handleConfirm: handleSelectClassDialogConfirm,
        handleCancel: handleSelectClassDialogCancel
    } = useSelectClassDialog();

    const commitStroke = useCommitMaskStroke({
        getCollectionId: () => collectionId,
        requestLabel
    });

    let lastBrushPoint = $state<{ x: number; y: number } | null>(null);
    let previewCanvas = $state<HTMLCanvasElement | null>(null);
    let isPreviewVisible = $state(false);
    // Set by a pointer down on this layer. Other layers also set the shared isDrawing flag.
    // The target is the selection at pointer down; null creates an annotation.
    let activeStroke: { annotationId: string | null; handle: StrokeHandle } | null = null;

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
        // An open picker resolves with null, so its stroke ends.
        handleSelectClassDialogCancel();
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
        drawStartFired = false;
        resetPreviewState();
    };

    interface SelectionState {
        annotationId: string | null;
        lastCreatedAnnotationId: string | null | undefined;
    }

    // A create that selects its annotation mid-stroke keeps a stroke without a selection. A
    // stroke on the selected annotation lasts while the store has its mask: the annotations may
    // lack a created annotation until the next reload.
    const keepsStroke = (
        stroke: NonNullable<typeof activeStroke>,
        { annotationId, lastCreatedAnnotationId }: SelectionState
    ) => {
        if (stroke.annotationId === null) {
            return annotationId === null || annotationId === lastCreatedAnnotationId;
        }
        return (
            annotationId === stroke.annotationId && commitStroke.currentMask(annotationId) !== null
        );
    };

    $effect(() => {
        // Each reload reruns the check, so a stroke on a deleted annotation ends.
        void sample.annotations;
        const selection: SelectionState = {
            annotationId: activeAnnotationId,
            lastCreatedAnnotationId: annotationLabelContext.lastCreatedAnnotationId
        };
        if (!annotationLabelContext.annotationId && selection.annotationId) {
            setAnnotationId(selection.annotationId);
        }
        if (!activeStroke || !keepsStroke(activeStroke, selection)) cancelStroke();
    });

    const isLocked = (annotationId: string | null) =>
        Boolean(annotationLabelContext.isAnnotationLocked?.(annotationId));

    const trackDrawStart = () => {
        if (drawStartFired) return;
        trackEvent('annotation_draw_started', {
            collection_id: collectionId,
            tool: 'brush',
            parent_sample_type: page.params.collection_type
        });
        drawStartFired = true;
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

        // The store shows the toasts of an invalid or failed stroke.
        void commitStroke.commit({ tool: 'brush', mode: 'add', pixels }, handle, annotationId);
    };

    const handleStrokeCancel = (e: PointerEvent) => {
        releasePointerCapture(e);
        cancelStroke();
    };
</script>

{#if brushCursor?.type === 'outline'}
    <path
        d={brushCursor.path}
        fill={withAlpha(drawerStrokeColor, 0.25)}
        stroke={drawerStrokeColor}
        stroke-width="1"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{:else if brushCursor?.type === 'circle'}
    <circle
        cx={brushCursor.center.x}
        cy={brushCursor.center.y}
        r={brushCursor.radius}
        fill={withAlpha(drawerStrokeColor, 0.25)}
        stroke={drawerStrokeColor}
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
    onpointermove={(e) => {
        if (!activeStroke || isLocked(activeStroke.annotationId)) return;

        const point = getImageCoordsFromMouse(e, interactionRect, sample.width, sample.height);
        if (!point) return;

        // Connect sampled points; dot-only strokes leave gaps on fast movement.
        previewApi.drawBrushLine({
            from: lastBrushPoint ?? point,
            to: point,
            brushSize,
            width: sample.width,
            height: sample.height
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
    onpointerdown={(e) => {
        e.currentTarget?.setPointerCapture?.(e.pointerId);

        const point = getImageCoordsFromMouse(e, interactionRect, sample.width, sample.height);
        if (!point) return;

        if (!annotationLabelContext.annotationId && activeAnnotationId) {
            setAnnotationId(activeAnnotationId);
        }

        if (isLocked(activeAnnotationId)) {
            releasePointerCapture(e);
            return;
        }

        trackDrawStart();
        activeStroke = { annotationId: activeAnnotationId, handle: commitStroke.begin() };
        setIsDrawing(true);
        lastBrushPoint = point;
        isPreviewVisible = false;
        previewApi.cancelScheduledPreviewCompose();
        previewApi.drawMaskToCanvas(
            commitStroke.currentMask(activeAnnotationId),
            sample.width,
            sample.height
        );
        previewApi.drawBrushDot({
            point,
            brushSize,
            width: sample.width,
            height: sample.height
        });
        previewApi.schedulePreviewCompose({
            width: sample.width,
            height: sample.height,
            color: parsedColor,
            isDrawing: Boolean(annotationLabelContext.isDrawing)
        });
    }}
/>

<SelectClassDialog
    bind:open={$selectClassDialogOpen}
    labels={labels.data?.map((l) => l.annotation_label_name ?? '').filter(Boolean) ?? []}
    onConfirm={handleSelectClassDialogConfirm}
    onCancel={handleSelectClassDialogCancel}
/>

<style>
    .previewHidden {
        visibility: hidden;
    }
</style>
