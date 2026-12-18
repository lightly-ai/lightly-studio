import { onDestroy, untrack } from 'svelte';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { getImageCoordsFromMouse } from '$lib/components/SampleAnnotation/utils';
import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
import { useSampleDetailsToolbarContext } from '$lib/contexts/SampleDetailsToolbar.svelte';
import { useAnnotationLabels, useSelectClassDialog } from '$lib/hooks';
import { useSlicResult } from './useSlicResult.svelte';
import { useSlicPreview } from './useSlicPreview.svelte';
import type { SuperpixelMaskEditor, SuperpixelStrokePreview } from '@lightly-ai/slic';
import { createSlicMaskEditor } from './createSlicMaskEditor';
import { createSlicStroke } from './createSlicStroke';
import { useCommitMaskStroke, type StrokeHandle } from '../useCommitMaskStroke';

interface SampleSlicRectProps {
    sample: {
        width: number;
        height: number;
        annotations: AnnotationView[];
    };
    interactionRect?: SVGRectElement | undefined | null;
    collectionId: string;
    drawerStrokeColor: string;
    imageUrl: string;
}

interface SelectionState {
    annotationId: string | null;
    lastCreatedAnnotationId: string | null | undefined;
}

export function useSlicInteraction(getProps: () => SampleSlicRectProps) {
    const { sample, interactionRect, collectionId, drawerStrokeColor, imageUrl } =
        $derived(getProps());

    const labels = useAnnotationLabels(() => ({ collectionId }));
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
    const {
        context: annotationLabelContext,
        setAnnotationId,
        setIsDrawing
    } = useAnnotationLabelContext();
    const { context: toolbarContext, setSlicStatus } = useSampleDetailsToolbarContext();

    const activeAnnotationId = $derived.by(() => {
        if (annotationLabelContext.annotationId) return annotationLabelContext.annotationId;
        if (annotationLabelContext.isOnAnnotationDetailsView) {
            return sample.annotations[0]?.sample_id ?? null;
        }
        return null;
    });

    const slic = useSlicResult(() => ({
        imageUrl,
        level: toolbarContext.slic.level,
        color: drawerStrokeColor
    }));
    const slicResult = $derived(slic.result);
    let isStrokeActive = $state(false);
    // The target is the selection at pointer down; null creates an annotation.
    let activeStroke: { annotationId: string | null; handle: StrokeHandle } | null = null;
    let editor: SuperpixelMaskEditor | null = null;
    const preview = useSlicPreview(() => ({
        width: slicResult?.segmentation.width ?? 0,
        height: slicResult?.segmentation.height ?? 0,
        color: drawerStrokeColor
    }));
    const stroke = createSlicStroke({
        getEditor: () => editor,
        onActiveChange: (active) => {
            isStrokeActive = active;
        }
    });
    const clearPreview = () => {
        preview.clear();
        stroke.cancel();
    };
    const cancelStroke = () => {
        activeStroke = null;
        clearPreview();
        setIsDrawing(false);
    };
    const renderStrokePreview = (stroke: SuperpixelStrokePreview) => {
        if (slicResult) preview.renderStroke(stroke.mask, sample.width, sample.height);
    };
    const updateHover = (point: { x: number; y: number } | null) => {
        if (point && editor && slicResult) preview.updateHover(point, editor);
    };

    const releasePointerCapture = (event: PointerEvent) => {
        const target = event.currentTarget as Element | null;
        if (target?.hasPointerCapture?.(event.pointerId))
            target.releasePointerCapture(event.pointerId);
    };

    const finishStroke = (event: PointerEvent) => {
        releasePointerCapture(event);
        if (!activeStroke) return;

        const { annotationId, handle } = activeStroke;
        activeStroke = null;
        preview.clearStroke();
        const result = stroke.commit();
        setIsDrawing(false);
        if (!result) return;

        // The store shows the toasts of an invalid or failed stroke.
        void commitStroke.commit({ tool: 'slic', ...result }, handle, annotationId);
    };

    onDestroy(() => {
        // An open picker resolves with null, so its stroke ends.
        handleSelectClassDialogCancel();
        setIsDrawing(false);
    });

    $effect(() => {
        setSlicStatus(slic.status);
    });

    // Primitives, so that a reload that passes a new sample keeps the editor.
    const width = $derived(sample.width);
    const height = $derived(sample.height);
    $effect(() => {
        const segmentation = slicResult?.segmentation;
        const size = { width, height };
        untrack(() => {
            cancelStroke();
            editor = segmentation
                ? createSlicMaskEditor({
                      segmentation,
                      ...size,
                      getMask: () => commitStroke.currentMask(activeAnnotationId)
                  })
                : null;
        });
    });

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
        untrack(() => {
            if (activeStroke && !keepsStroke(activeStroke, selection)) cancelStroke();
        });
    });

    const onpointermove = (event: PointerEvent) => {
        const point = getImageCoordsFromMouse(
            event,
            interactionRect ?? null,
            sample.width,
            sample.height
        );
        if (isStrokeActive && point && editor) {
            const preview = stroke.extend(point);
            if (preview) renderStrokePreview(preview);
        } else {
            updateHover(point);
        }
    };
    const onpointerleave = () => {
        if (!isStrokeActive) clearPreview();
    };
    const isStrokeBlocked = (event: PointerEvent) => {
        const isNonPrimaryButton = event.button !== undefined && event.button !== 0;
        const isTargetLocked = !!annotationLabelContext.isAnnotationLocked?.(activeAnnotationId);
        return isNonPrimaryButton || isTargetLocked;
    };
    const onpointerdown = (event: PointerEvent) => {
        const point = getImageCoordsFromMouse(
            event,
            interactionRect ?? null,
            sample.width,
            sample.height
        );
        if (!point) return;
        // The editor reads the current mask of the target from the store here.
        const selection = isStrokeBlocked(event) ? null : stroke.begin(point);
        if (!selection) {
            releasePointerCapture(event);
            return;
        }
        activeStroke = { annotationId: activeAnnotationId, handle: commitStroke.begin() };
        (event.currentTarget as Element | null)?.setPointerCapture?.(event.pointerId);
        setIsDrawing(true);
        renderStrokePreview(selection);
        updateHover(point);
    };
    const onpointercancel = (event: PointerEvent) => {
        releasePointerCapture(event);
        cancelStroke();
    };
    return {
        get boundaryDataUrl() {
            return slic.boundaryDataUrl;
        },
        get strokeMaskDataUrl() {
            return preview.strokeMaskDataUrl;
        },
        get hoverMaskDataUrl() {
            return preview.hoverMaskDataUrl;
        },
        get labels() {
            return labels.data ?? [];
        },
        selectClassDialogOpen,
        handleSelectClassDialogConfirm,
        handleSelectClassDialogCancel,
        onpointermove,
        onpointerleave,
        onpointerdown,
        onpointerup: finishStroke,
        onpointercancel
    };
}
