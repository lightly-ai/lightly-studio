<script lang="ts">
    import { onDestroy } from 'svelte';
    import { toast } from 'svelte-sonner';
    import {
        AnnotationType,
        type AnnotationUpdateInput,
        type AnnotationView
    } from '$lib/api/lightly_studio_local';
    import {
        decodeRLEToBinaryMask,
        getImageCoordsFromMouse
    } from '$lib/components/SampleAnnotation/utils';
    import { withAlpha } from '$lib/utils';
    import parseColor from '$lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor';
    import {
        useSelectClassDialog,
        usePendingOperations,
        useCollectionWithChildren,
        useSegmentationMaskBrush,
        useSegmentationMaskPreview,
        getBrushCursor,
        useAnnotationLabels,
        useAnnotation,
        useAnnotationLabelContext,
        useDeleteAnnotation
    } from '$lib/hooks';
    import { page } from '$app/state';
    import { usePostHog } from '$lib/hooks';
    import type { EditRequestOptions } from '$lib/hooks/useReversibleActions';
    import type { MaskShape } from '$lib/contexts/SampleDetailsToolbar.svelte';
    import type { PolygonPoint } from '$lib/utils';
    import { applyPolygonToMask, MaskPolygonDrawer } from '../MaskPolygonDrawer';
    import type { PendingChange } from '../pendingChange';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import SelectClassDialog from '$lib/components/SelectClassDialog/SelectClassDialog.svelte';

    type SampleSegmentationMaskRectProps = {
        sample: {
            width: number;
            height: number;
            annotations: AnnotationView[];
        };
        interactionRect?: SVGRectElement | undefined | null;
        mousePosition: { x: number; y: number } | null;
        sampleId: string;
        collectionId: string;
        brushSize: number;
        shape: MaskShape;
        /** The zoom, for the screen distances of the polygon drawer. */
        scale: number;
        isPanning: boolean;
        drawerStrokeColor: string;
        previewOpacity: number;
        annotationLabel?: string | null | undefined;
        annotationType?: string | null | undefined;
        refetch: () => void;
        onFinishBrushPendingChange?: (pendingChange: PendingChange) => void;
    };

    let {
        sample,
        interactionRect = $bindable<SVGRectElement>(),
        sampleId,
        collectionId,
        brushSize,
        shape,
        scale,
        isPanning,
        drawerStrokeColor,
        previewOpacity,
        mousePosition,
        refetch,
        onFinishBrushPendingChange
    }: SampleSegmentationMaskRectProps = $props();

    const {
        context: annotationLabelContext,
        setIsDrawing,
        setAnnotationId,
        isAnnotationLocked
    } = useAnnotationLabelContext();

    const { trackEvent } = usePostHog();
    let drawStartFired = false;

    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId: () => collectionId });

    const labels = useAnnotationLabels(() => ({ collectionId }));

    const activeAnnotationId = $derived.by(() => {
        if (annotationLabelContext.annotationId) return annotationLabelContext.annotationId;

        if (annotationLabelContext.isOnAnnotationDetailsView) {
            return sample.annotations[0]?.sample_id ?? null;
        }

        return null;
    });
    const annotationApi = useAnnotation(() => ({
        collectionId,
        annotationId: activeAnnotationId ?? '',
        enabled: !!activeAnnotationId
    }));
    const datasetId = $derived(page.params.dataset_id!);
    const { refetch: refetchRootCollection } = useCollectionWithChildren({
        getCollectionId: () => datasetId
    });

    const {
        open: selectClassDialogOpen,
        requestLabel,
        handleConfirm: handleSelectClassDialogConfirm,
        handleCancel: handleSelectClassDialogCancel
    } = useSelectClassDialog();

    const brushApi = $derived.by(() =>
        useSegmentationMaskBrush({
            collectionId,
            datasetId,
            sampleId,
            sample,
            annotations: sample.annotations,
            refetch,
            deleteAnnotation: (annotationId, annotationType, options) =>
                deleteAnnotation(annotationId, annotationType, undefined, options),
            requestLabel,
            onAnnotationCreated: () => {
                // Only refresh root collection if there were no annotations before
                if (sample.annotations.length === 0) {
                    refetchRootCollection();
                }
            }
        })
    );

    let baseMask = $state<Uint8Array | null>(null);
    let selectedAnnotation = $state<AnnotationView | null>(null);
    let lastBrushPoint = $state<{ x: number; y: number } | null>(null);
    let previewCanvas = $state<HTMLCanvasElement | null>(null);
    let isPreviewVisible = $state(false);
    // Set by a pointer down on this layer. Other layers also set the shared isDrawing flag.
    let activeStroke: { annotationId: string | null } | null = null;

    const PREVIEW_FILL_ALPHA = 0.25;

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

    const {
        startPending: startFinishBrushPending,
        endPending: endFinishBrushPending,
        resetPending: resetFinishBrushPending
    } = usePendingOperations({
        operationPrefix: 'brush',
        onPendingChange: (pendingChange: PendingChange) => {
            onFinishBrushPendingChange?.(pendingChange);
        }
    });

    onDestroy(() => {
        resetFinishBrushPending();
        setIsDrawing(false);
        previewApi.destroy();
    });

    const resetPreviewState = ({ clearDrawing = true }: { clearDrawing?: boolean } = {}) => {
        if (clearDrawing) {
            setIsDrawing(false);
        }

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

    const isStrokeOnAnnotation = (annotation: AnnotationView | undefined) =>
        Boolean(activeStroke && annotation?.sample_id === activeStroke.annotationId);

    $effect(() => {
        if (!activeAnnotationId) {
            cancelStroke();
            selectedAnnotation = null;
            baseMask = null;
            return;
        }

        if (!annotationLabelContext.annotationId && activeAnnotationId) {
            setAnnotationId(activeAnnotationId);
        }

        const ann = sample.annotations?.find((a) => a.sample_id === activeAnnotationId);

        const rle = ann?.segmentation_details?.segmentation_mask;
        // A refetch of the annotations during a stroke must not cancel the stroke.
        if (!isStrokeOnAnnotation(ann)) {
            cancelStroke();
        }

        if (!ann) {
            const emptyMask = new Uint8Array(sample.width * sample.height);
            baseMask = emptyMask;
            selectedAnnotation = null;
            return;
        }

        if (!rle) {
            const emptyMask = new Uint8Array(sample.width * sample.height);
            baseMask = emptyMask;
            selectedAnnotation = ann;
            return;
        }

        const decodedMask = decodeRLEToBinaryMask(rle, sample.width, sample.height);
        // Base mask is copied into the source canvas on pointer down.
        baseMask = decodedMask;
        selectedAnnotation = ann;
    });

    // Throws on failure, so finishBrush and undo know that nothing was saved.
    const updateAnnotation = async (input: AnnotationUpdateInput, options?: EditRequestOptions) => {
        try {
            await annotationApi.updateAnnotationOrThrow(input, options);
        } catch (error) {
            toast.error('Failed to update annotation:' + (error as Error).message);
            throw error;
        }
        toast.success('Annotation updated successfully');
        refetch();
    };

    const resolveSelectedAnnotation = () => {
        if (selectedAnnotation) return selectedAnnotation;
        if (!activeAnnotationId) return null;

        return sample.annotations.find((a) => a.sample_id === activeAnnotationId) ?? null;
    };

    const isLocked = (annotation: ReturnType<typeof resolveSelectedAnnotation>) =>
        Boolean(annotation && isAnnotationLocked(annotation.sample_id));

    // A stroke drawn during a save builds on its pixels, so a failed save would leak into it.
    let isSaving = $state(false);
    const canStartStroke = () => !isSaving && !isLocked(resolveSelectedAnnotation());

    const trackDrawStart = () => {
        if (drawStartFired) return;
        trackEvent('annotation_draw_started', {
            collection_id: collectionId,
            tool: shape === 'polygon' ? 'polygon' : 'brush',
            annotation_type: AnnotationType.SEGMENTATION_MASK,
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
        // The canvas holds no stroke, so a save would replace the mask with an empty one.
        if (!activeStroke) return;

        activeStroke = null;
        drawStartFired = false;
        resetPreviewState({ clearDrawing: false });

        const updatedMask = previewApi.toBinaryMaskFromCanvas(sample.width, sample.height);
        if (!updatedMask) {
            setIsDrawing(false);
            return;
        }
        commitMask(updatedMask);
    };

    // Saves the mask to the selected annotation, or to a new one. Needs `isDrawing`.
    const commitMask = (updatedMask: Uint8Array) => {
        const targetAnnotation = resolveSelectedAnnotation();
        if (isLocked(targetAnnotation)) {
            setIsDrawing(false);
            return;
        }
        // The next stroke builds on this one before the refetch arrives.
        const previousBaseMask = baseMask;
        baseMask = updatedMask;

        isSaving = true;
        const pendingOperation = startFinishBrushPending();
        void (async () => {
            let isSaved = false;
            try {
                isSaved = await brushApi.finishBrush(
                    updatedMask,
                    targetAnnotation,
                    // Wait for the class list, so an existing class does not count as missing.
                    labels.data ?? labels.refetch().then((result) => result.data),
                    updateAnnotation,
                    annotationLabelContext.lockedAnnotationIds
                );
            } catch (error) {
                console.error('Failed to finish brush stroke:', error);
            } finally {
                // A cancelled class picker saves nothing, so the next stroke must not keep it.
                if (!isSaved && baseMask === updatedMask) baseMask = previousBaseMask;
                isSaving = false;
                endFinishBrushPending(pendingOperation);
            }
        })();
    };

    const handleStrokeCancel = (e: PointerEvent) => {
        releasePointerCapture(e);
        cancelStroke();
    };

    // While drawing, the container hides the saved mask, so the preview shows it.
    const handlePolygonStart = () => {
        if (!annotationLabelContext.annotationId && activeAnnotationId) {
            setAnnotationId(activeAnnotationId);
        }
        trackDrawStart();
        activeStroke = { annotationId: activeAnnotationId };
        setIsDrawing(true);
        previewApi.drawMaskToCanvas(baseMask, sample.width, sample.height);
        previewApi.schedulePreviewCompose({
            width: sample.width,
            height: sample.height,
            color: parsedColor,
            isDrawing: true
        });
    };

    const handlePolygonComplete = (vertices: PolygonPoint[]) => {
        // A stroke cancelled during the draft, for example by a removed mask, saves nothing.
        if (!activeStroke) {
            setIsDrawing(false);
            return;
        }
        activeStroke = null;
        drawStartFired = false;
        resetPreviewState({ clearDrawing: false });
        const mask = baseMask ?? new Uint8Array(sample.width * sample.height);
        // A refetch during the draft can end the drawing state that the save needs.
        setIsDrawing(true);
        commitMask(
            applyPolygonToMask({
                mask,
                vertices,
                width: sample.width,
                height: sample.height
            })
        );
    };
</script>

{#if shape === 'polygon'}
    <MaskPolygonDrawer
        bind:interactionRect
        {sample}
        {sampleId}
        targetAnnotationId={activeAnnotationId}
        {scale}
        {isPanning}
        strokeColor={drawerStrokeColor}
        fillColor={withAlpha(drawerStrokeColor, PREVIEW_FILL_ALPHA)}
        canStart={canStartStroke}
        onStart={handlePolygonStart}
        onComplete={handlePolygonComplete}
        onCancel={cancelStroke}
    />
{:else if brushCursor?.type === 'outline'}
    <path
        d={brushCursor.path}
        fill={withAlpha(drawerStrokeColor, PREVIEW_FILL_ALPHA)}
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
        fill={withAlpha(drawerStrokeColor, PREVIEW_FILL_ALPHA)}
        stroke={drawerStrokeColor}
        stroke-width="1"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{/if}
<foreignObject
    pointer-events="none"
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
        style="width: 100%; height: 100%;"
    ></canvas>
</foreignObject>
{#if shape === 'freehand'}
    <SampleAnnotationRect
        bind:interactionRect
        {sample}
        cursor="crosshair"
        onpointermove={(e) => {
            if (!activeStroke) return;
            if (isLocked(resolveSelectedAnnotation())) return;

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

            if (!canStartStroke()) {
                releasePointerCapture(e);
                return;
            }

            trackDrawStart();
            activeStroke = { annotationId: activeAnnotationId };
            setIsDrawing(true);
            lastBrushPoint = point;
            isPreviewVisible = false;
            previewApi.cancelScheduledPreviewCompose();
            previewApi.drawMaskToCanvas(baseMask, sample.width, sample.height);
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
{/if}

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
