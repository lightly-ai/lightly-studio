<script lang="ts">
    import { onDestroy } from 'svelte';
    import type {
        AnnotationUpdateInput,
        AnnotationView
    } from '#lib/api/lightly_studio_local/index.ts';
    import {
        decodeRLEToBinaryMask,
        getImageCoordsFromMouse
    } from '#lib/components/SampleAnnotation/utils.ts';
    import { withAlpha } from '#lib/utils/index.ts';
    import parseColor from '#lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor.ts';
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
    } from '#lib/hooks/index.ts';
    import { page } from '$app/state';
    import { usePostHog } from '#lib/hooks/index.ts';
    import type { EditRequestOptions } from '#lib/hooks/useReversibleActions.ts';
    import type { PendingChange } from '../pendingChange';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import SelectClassDialog from '#lib/components/SelectClassDialog/SelectClassDialog.svelte';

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
        drawerStrokeColor,
        previewOpacity,
        mousePosition,
        refetch,
        onFinishBrushPendingChange
    }: SampleSegmentationMaskRectProps = $props();

    const {
        context: annotationLabelContext,
        setIsDrawing,
        setAnnotationId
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

    const updateAnnotation = async (input: AnnotationUpdateInput, options?: EditRequestOptions) => {
        await annotationApi.updateAnnotation(input, options);
        refetch();
    };

    const resolveSelectedAnnotation = () => {
        if (selectedAnnotation) return selectedAnnotation;
        if (!activeAnnotationId) return null;

        return sample.annotations.find((a) => a.sample_id === activeAnnotationId) ?? null;
    };

    const isLocked = (annotation: ReturnType<typeof resolveSelectedAnnotation>) =>
        Boolean(annotation && annotationLabelContext.isAnnotationLocked?.(annotation.sample_id));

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
        // The canvas holds no stroke, so a save would replace the mask with an empty one.
        if (!activeStroke) return;

        activeStroke = null;
        drawStartFired = false;
        resetPreviewState({ clearDrawing: false });

        const targetAnnotation = resolveSelectedAnnotation();
        if (isLocked(targetAnnotation)) {
            setIsDrawing(false);
            return;
        }

        const updatedMask = previewApi.toBinaryMaskFromCanvas(sample.width, sample.height);
        if (!updatedMask) {
            setIsDrawing(false);
            return;
        }
        // Keep local base in sync after committing stroke.
        baseMask = updatedMask;

        const pendingOperation = startFinishBrushPending();
        void (async () => {
            try {
                await brushApi.finishBrush(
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
                endFinishBrushPending(pendingOperation);
            }
        })();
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
        if (!activeStroke) return;
        const currentAnnotation = resolveSelectedAnnotation();
        if (
            currentAnnotation &&
            annotationLabelContext.isAnnotationLocked?.(currentAnnotation.sample_id)
        )
            return;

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

        if (isLocked(resolveSelectedAnnotation())) {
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
