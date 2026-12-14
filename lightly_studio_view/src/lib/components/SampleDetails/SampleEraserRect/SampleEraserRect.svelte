<script lang="ts">
    import { page } from '$app/state';
    import { onDestroy } from 'svelte';
    import type { AnnotationUpdateInput, AnnotationView } from '$lib/api/lightly_studio_local';
    import {
        decodeRLEToBinaryMask,
        getImageCoordsFromMouse
    } from '$lib/components/SampleAnnotation/utils';
    import parseColor from '$lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { useAnnotation } from '$lib/hooks/useAnnotation/useAnnotation';
    import { useAnnotationDeleteNavigation } from '$lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation';
    import { useAnnotationCollections } from '$lib/hooks';
    import { useAnnotationLabels } from '$lib/hooks/useAnnotationLabels/useAnnotationLabels';
    import { useCreateAnnotation } from '$lib/hooks/useCreateAnnotation/useCreateAnnotation';
    import { useDeleteAnnotation } from '$lib/hooks/useDeleteAnnotation/useDeleteAnnotation';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import type { EditRequestOptions } from '$lib/hooks/useReversibleActions';
    import type { BrushShape } from '$lib/contexts/SampleDetailsToolbar.svelte';
    import type { PolygonPoint } from '$lib/utils';
    import { applyPolygonToMask, MaskPolygonDrawer } from '../MaskPolygonDrawer';
    import { getBrushCursor, useSegmentationMaskPreview } from '$lib/hooks';
    import { usePendingOperations } from '$lib/hooks/usePendingOperations/usePendingOperations';
    import { useSegmentationMaskEraser } from '$lib/hooks/useSegmentationMaskEraser';
    import { addAnnotationDeleteToUndoStack } from '$lib/services/addAnnotationDeleteToUndoStack';
    import type { PendingChange } from '../pendingChange';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import { toast } from 'svelte-sonner';

    type Props = {
        sample: {
            width: number;
            height: number;
            annotations: AnnotationView[];
        };
        interactionRect?: SVGRectElement | null;
        mousePosition: { x: number; y: number } | null;
        sampleId: string;
        collectionId: string;
        brushSize: number;
        brushShape: BrushShape;
        /** The zoom, for the screen distances of the polygon drawer. */
        scale: number;
        isPanning: boolean;
        drawerStrokeColor: string;
        previewOpacity: number;
        refetch: () => void;
        onFinishErasePendingChange?: (pendingChange: PendingChange) => void;
    };

    let {
        sample,
        interactionRect = $bindable<SVGRectElement>(),
        mousePosition,
        sampleId,
        collectionId,
        brushSize,
        brushShape,
        scale,
        isPanning,
        drawerStrokeColor,
        previewOpacity,
        refetch,
        onFinishErasePendingChange
    }: Props = $props();

    const {
        context: annotationLabelContext,
        setIsDrawing,
        setAnnotationId,
        isAnnotationLocked
    } = useAnnotationLabelContext();

    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId: () => collectionId });
    const annotationLabels = useAnnotationLabels(() => ({ collectionId }));
    const annotationCollectionsQuery = useAnnotationCollections(() => ({ collectionId }));
    const annotationSources = $derived(annotationCollectionsQuery.data ?? []);
    const { addReversibleAction } = useGlobalStorage();
    const { createAnnotation } = useCreateAnnotation({ getCollectionId: () => collectionId });
    const eraserApi = $derived.by(() =>
        useSegmentationMaskEraser({
            collectionId,
            sample,
            refetch: annotationLabelContext.isOnAnnotationDetailsView ? undefined : refetch
        })
    );

    const annotationApi = useAnnotation(() => ({
        collectionId,
        annotationId: annotationLabelContext.annotationId ?? '',
        enabled: !!annotationLabelContext.annotationId
    }));

    const NO_ANNOTATION_SELECTED_MESSAGE = 'No annotation selected for erasing';
    const LOCKED_MESSAGE = 'This annotation is locked';
    const ERASER_PREVIEW_FILL = 'rgba(255, 255, 255, 0.15)';

    let baseMask = $state<Uint8Array | null>(null);
    let selectedAnnotation = $state<AnnotationView | null>(null);
    let lastBrushPoint = $state<{ x: number; y: number } | null>(null);
    let previewCanvas = $state<HTMLCanvasElement | null>(null);
    let isPreviewVisible = $state(false);
    // Set by a pointer down on this layer. Other layers also set the shared isDrawing flag.
    let activeStroke: { annotationId: string } | null = null;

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
        startPending: startFinishErasePending,
        endPending: endFinishErasePending,
        resetPending: resetFinishErasePending
    } = usePendingOperations({
        operationPrefix: 'eraser',
        onPendingChange: (pendingChange: PendingChange) => {
            onFinishErasePendingChange?.(pendingChange);
        }
    });

    onDestroy(() => {
        resetFinishErasePending();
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
        resetPreviewState();
    };

    $effect(() => {
        const annId = annotationLabelContext.annotationId;
        if (!annId) {
            cancelStroke();
            baseMask = null;
            selectedAnnotation = null;
            return;
        }

        const ann = sample.annotations.find((a) => a.sample_id === annId);
        const rle = ann?.segmentation_details?.segmentation_mask;

        if (!rle) {
            toast.error('No segmentation mask to erase');
            cancelStroke();
            baseMask = null;
            selectedAnnotation = null;
            return;
        }

        baseMask = decodeRLEToBinaryMask(rle, sample.width, sample.height);
        selectedAnnotation = ann;
        // A refetch of the annotations during a stroke must not cancel the stroke.
        if (activeStroke?.annotationId !== annId) {
            cancelStroke();
        }
    });

    const updateAnnotation = async (input: AnnotationUpdateInput, options?: EditRequestOptions) => {
        await annotationApi.updateAnnotation(input, options);
        refetch();
    };

    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type ?? page.data.collectionType);
    const currentAnnotationId = $derived(
        annotationLabelContext.annotationId ?? sample.annotations[0]?.sample_id ?? ''
    );

    const { gotoNextAnnotation } = $derived.by(() =>
        useAnnotationDeleteNavigation({
            annotationId: currentAnnotationId,
            collectionId,
            datasetId,
            collectionType
        })
    );

    async function deleteAnn() {
        const labels = annotationLabels.data;

        const annotation = sample.annotations.find(
            (a) => a.sample_id === annotationLabelContext.annotationId
        );

        if (!(annotation || labels)) return;

        try {
            addAnnotationDeleteToUndoStack({
                annotation: annotation!,
                labels: labels!,
                sources: annotationSources,
                addReversibleAction,
                createAnnotation,
                deleteAnnotation: (annotationId, annotationType, options) =>
                    deleteAnnotation(annotationId, annotationType, undefined, options),
                refetch
            });

            await deleteAnnotation(annotation!.sample_id, annotation!.annotation_type);
            toast.success('Annotation deleted successfully');

            if (annotationLabelContext.isOnAnnotationDetailsView) return gotoNextAnnotation();

            refetch();
            setAnnotationId(null);
        } catch (error) {
            toast.error('Failed to delete annotation. Please try again.');
            console.error('Error deleting annotation:', error);
        }
    }

    const releasePointerCapture = (e: PointerEvent) => {
        const pointerTarget = e.currentTarget as Element | null;
        pointerTarget?.releasePointerCapture?.(e.pointerId);
    };

    const handleStrokeComplete = (e: PointerEvent) => {
        releasePointerCapture(e);
        // The canvas holds no stroke, so a save would erase the whole mask.
        if (!activeStroke) {
            resetPreviewState();
            return;
        }

        activeStroke = null;
        resetPreviewState({ clearDrawing: false });

        const updatedMask = previewApi.toBinaryMaskFromCanvas(sample.width, sample.height);
        if (!updatedMask) {
            setIsDrawing(false);
            return;
        }
        commitErase(updatedMask);
    };

    const isSelectionLocked = () => isAnnotationLocked(annotationLabelContext.annotationId);

    // The annotation can get locked during a stroke or a polygon draft.
    const commitErase = (updatedMask: Uint8Array) => {
        if (isSelectionLocked()) {
            setIsDrawing(false);
            toast.error(LOCKED_MESSAGE);
            return;
        }
        baseMask = updatedMask;
        const pendingOperation = startFinishErasePending();
        setIsDrawing(false);
        void eraserApi
            .finishErase(updatedMask, selectedAnnotation, updateAnnotation, deleteAnn)
            .catch((error) => {
                console.error('Failed to finish erase stroke:', error);
            })
            .finally(() => {
                endFinishErasePending(pendingOperation);
            });
    };

    const handleStrokeCancel = (e: PointerEvent) => {
        releasePointerCapture(e);
        cancelStroke();
    };

    const canStartPolygon = () => {
        if (!annotationLabelContext.annotationId) {
            toast.error(NO_ANNOTATION_SELECTED_MESSAGE);
            return false;
        }
        if (isSelectionLocked()) {
            toast.error(LOCKED_MESSAGE);
            return false;
        }
        return baseMask !== null;
    };

    // While drawing, the container hides the saved mask, so the preview shows it.
    const handlePolygonStart = () => {
        activeStroke = { annotationId: annotationLabelContext.annotationId! };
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
        const isStrokeCancelled = !activeStroke;
        activeStroke = null;
        resetPreviewState({ clearDrawing: false });
        if (isStrokeCancelled || !baseMask) {
            setIsDrawing(false);
            return;
        }
        commitErase(
            applyPolygonToMask({
                mask: baseMask,
                vertices,
                width: sample.width,
                height: sample.height,
                value: 0
            })
        );
    };
</script>

{#if brushShape === 'polygon'}
    <MaskPolygonDrawer
        bind:interactionRect
        {sample}
        {sampleId}
        targetAnnotationId={annotationLabelContext.annotationId ?? null}
        {scale}
        {isPanning}
        strokeColor="white"
        fillColor={ERASER_PREVIEW_FILL}
        canStart={canStartPolygon}
        onStart={handlePolygonStart}
        onComplete={handlePolygonComplete}
        onCancel={cancelStroke}
    />
{:else if brushCursor?.type === 'outline'}
    <path
        d={brushCursor.path}
        fill={ERASER_PREVIEW_FILL}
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
        fill={ERASER_PREVIEW_FILL}
        stroke="white"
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

{#if brushShape === 'freehand'}
    <SampleAnnotationRect
        bind:interactionRect
        {sample}
        cursor="crosshair"
        onpointerdown={(e) => {
            e.currentTarget?.setPointerCapture?.(e.pointerId);

            if (!annotationLabelContext.annotationId)
                return toast.error(NO_ANNOTATION_SELECTED_MESSAGE);
            if (!baseMask) return;

            const point = getImageCoordsFromMouse(e, interactionRect, sample.width, sample.height);
            if (!point) return;

            activeStroke = { annotationId: annotationLabelContext.annotationId };
            setIsDrawing(true);
            lastBrushPoint = point;
            isPreviewVisible = false;
            previewApi.cancelScheduledPreviewCompose();
            previewApi.drawMaskToCanvas(baseMask, sample.width, sample.height);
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
{/if}

<style>
    .previewHidden {
        visibility: hidden;
    }
</style>
