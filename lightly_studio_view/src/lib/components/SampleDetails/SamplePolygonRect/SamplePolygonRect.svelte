<script lang="ts">
    import { onDestroy } from 'svelte';
    import { drag, type D3DragEvent } from 'd3-drag';
    import { select } from 'd3-selection';
    import { toast } from 'svelte-sonner';
    import { page } from '$app/state';
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import {
        getCreateLabelErrorMessage,
        isAnnotationSourceBlocked,
        useCreateLabel,
        usePendingBoxClass,
        useStickyClassName
    } from '$lib/hooks';
    import { useAnnotationLabels } from '$lib/hooks/useAnnotationLabels/useAnnotationLabels';
    import { useCreateAnnotation } from '$lib/hooks/useCreateAnnotation/useCreateAnnotation';
    import { useDeleteAnnotation } from '$lib/hooks/useDeleteAnnotation/useDeleteAnnotation';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { addAnnotationCreateToUndoStack } from '$lib/services/addAnnotationCreateToUndoStack';
    import { isPolygonAnnotation } from '$lib/services/types';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import { getLabelColor } from '$lib/utils';
    import { createLabelIdLookup } from '../SampleObjectDetectionRect/createLabelIdLookup';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import { polygonsToSvgPath } from '$lib/components/SampleAnnotation/utils';
    import {
        clampPoint,
        getPointsBox,
        partToSvgPath,
        usePolygonEdits,
        type Part,
        type Point
    } from '../PolygonEditLayer';

    type DragEvent = D3DragEvent<SVGRectElement, unknown, unknown>;

    interface Props {
        sample: { width: number; height: number; annotations: AnnotationView[] };
        sampleId: string;
        collectionId: string;
        drawerStrokeColor: string;
        scale: number;
        // Space pans the view and keeps the unfinished polygon.
        isPanning: boolean;
        refetch: () => void;
        interactionRect?: SVGRectElement | null;
        // Whether the tool needs every click: while it draws, or while Shift adds a part.
        isTakingAllClicks?: boolean;
    }

    let {
        sample,
        sampleId,
        collectionId,
        drawerStrokeColor,
        scale,
        isPanning,
        refetch,
        interactionRect = $bindable<SVGRectElement>(),
        isTakingAllClicks = $bindable(false)
    }: Props = $props();

    const MIN_VERTICES = 3;
    const CLOSE_RADIUS_PX = 8;
    const TRACE_SPACING_PX = 12;
    const VERTEX_RADIUS_PX = 4;

    let draft = $state<Part>([]);
    let pointer = $state<Point | null>(null);
    // A closed polygon that waits for its class or for the server.
    let pendingPart = $state<Part | null>(null);
    let addsPart = $state(false);
    let isShiftHeld = $state(false);
    let isClosingClick = false;
    // Whether the current trace went beyond the close radius of the first vertex.
    let hasTraceLeftStart = false;

    const {
        context: labelContext,
        setAnnotationId,
        setAnnotationLabel,
        setIsDrawing
    } = useAnnotationLabelContext();
    const { customLabelColorsStore } = useCustomLabelColors();
    const { addReversibleAction } = useGlobalStorage();
    const stickyClass = useStickyClassName(() => collectionId);
    const { requestClass, cancel: cancelClassRequest } = usePendingBoxClass();
    const labels = useAnnotationLabels(() => ({ collectionId }));
    const { createLabel } = useCreateLabel({ getCollectionId: () => collectionId });
    const { createAnnotation } = useCreateAnnotation({ getCollectionId: () => collectionId });
    const { deleteAnnotation } = useDeleteAnnotation({ getCollectionId: () => collectionId });

    const selectedPolygon = $derived(
        sample.annotations.find(
            (annotation) =>
                annotation.sample_id === labelContext.annotationId &&
                isPolygonAnnotation(annotation)
        )
    );
    // The polygon that gets the new part: the selected one, while Shift is held or during a
    // drawing started with Shift.
    const addPartTarget = $derived(
        (draft.length > 0 ? addsPart : isShiftHeld) ? selectedPolygon : undefined
    );
    const addPartTargetLabel = $derived(addPartTarget?.annotation_label.annotation_label_name);
    const drawColor = $derived(
        addPartTargetLabel
            ? getLabelColor($customLabelColorsStore, addPartTargetLabel)
            : drawerStrokeColor
    );

    const { savePolygons } = usePolygonEdits({
        getAnnotation: () => selectedPolygon,
        getCollectionId: () => collectionId,
        refetch: () => refetch()
    });

    const datasetId = $derived(page.params.dataset_id!);
    const getLabelId = createLabelIdLookup({
        getLabels: async () => labels.data ?? (await labels.refetch()).data ?? [],
        createLabel: async (className) => {
            const label = await createLabel({
                dataset_id: datasetId,
                annotation_label_name: className
            });
            return label.annotation_label_id!;
        },
        getDatasetId: () => datasetId
    });

    const screenDistance = ([ax, ay]: Point, [bx, by]: Point) =>
        Math.hypot(ax - bx, ay - by) * scale;

    const canClose = $derived(draft.length >= MIN_VERTICES);
    $effect(() => {
        isTakingAllClicks = draft.length > 0 || isShiftHeld;
    });
    const cancelDraft = () => {
        draft = [];
        setIsDrawing(false);
    };

    const startDraft = (shiftKey: boolean) => {
        addsPart = shiftKey && selectedPolygon !== undefined;
        if (!addsPart) setAnnotationId(null);
        setIsDrawing(true);
    };

    const closeDraft = () => {
        const part = draft;
        cancelDraft();
        if (addsPart) {
            void savePolygons([...selectedPolygon!.polygon_details!.polygons, part]);
            return;
        }
        void createPolygon(part);
    };

    const createPolygon = async (part: Part) => {
        if (isAnnotationSourceBlocked(labelContext)) return;
        pendingPart = part;
        try {
            const className = stickyClass.current ?? (await requestClass(getPointsBox(part)));
            if (!className) return;
            const annotation = await createAnnotation({
                parent_sample_id: sampleId,
                annotation_type: 'polygon',
                polygons: [part],
                annotation_label_id: await getLabelId(className),
                annotation_collection_name: labelContext.annotationSource ?? undefined
            });
            addAnnotationCreateToUndoStack({
                annotation,
                addReversibleAction,
                deleteAnnotation,
                refetch
            });
            refetch();
            setAnnotationId(annotation.sample_id);
            // The drawing tools take their color from the class of the selected annotation.
            setAnnotationLabel(className);
        } catch (error) {
            toast.error(getCreateLabelErrorMessage(error, 'Failed to create the polygon.'));
        } finally {
            pendingPart = null;
        }
    };

    const onPointerDown = (event: DragEvent) => {
        const point = clampPoint([event.x, event.y], sample);
        isClosingClick = canClose && isNearStart(point);
        if (isClosingClick) {
            closeDraft();
            return;
        }
        if (draft.length === 0) startDraft(event.sourceEvent.shiftKey);
        draft = [...draft, point];
        hasTraceLeftStart = false;
    };

    // Holding the button traces: a vertex every few screen pixels.
    const onPointerDrag = (event: DragEvent) => {
        const point = clampPoint([event.x, event.y], sample);
        pointer = point;
        if (isClosingClick || draft.length === 0) return;
        if (screenDistance(point, draft[draft.length - 1]) < TRACE_SPACING_PX) return;
        draft = [...draft, point];
        hasTraceLeftStart ||= !isNearStart(point);
    };

    // A trace that ends back at the first vertex closes the polygon.
    const onPointerUp = (event: DragEvent) => {
        const point = clampPoint([event.x, event.y], sample);
        if (isClosingClick || !hasTraceLeftStart || !isNearStart(point)) return;
        draft = dropTrailingVerticesNearStart(draft);
        if (canClose) closeDraft();
    };

    const isNearStart = (point: Point) => screenDistance(point, draft[0]) <= CLOSE_RADIUS_PX;

    // The last traced vertices lie on top of the first one. They would add a tiny closing edge.
    const dropTrailingVerticesNearStart = (part: Part): Part => {
        let end = part.length;
        while (end > MIN_VERTICES && isNearStart(part[end - 1])) end -= 1;
        return part.slice(0, end);
    };

    $effect(() => {
        const rect = interactionRect;
        if (!rect) return;
        const behavior = drag<SVGRectElement, unknown>()
            .on('start', onPointerDown)
            .on('drag', onPointerDrag)
            .on('end', onPointerUp);
        select(rect).call(behavior);
        return () => select(rect).on('.drag', null);
    });

    const onPointerMove = (event: PointerEvent) => {
        const svgRect = interactionRect!.getBoundingClientRect();
        pointer = [
            ((event.clientX - svgRect.left) / svgRect.width) * sample.width,
            ((event.clientY - svgRect.top) / svgRect.height) * sample.height
        ];
    };

    const trackShift = (event: KeyboardEvent) => {
        isShiftHeld = event.shiftKey;
    };

    // Capture phase, so the keys edit the unfinished polygon before the panel shortcuts run.
    const onKeyDown = (event: KeyboardEvent) => {
        trackShift(event);
        if (draft.length === 0) return;
        if (event.key === 'Enter' && canClose) closeDraft();
        else if (event.key === 'Backspace') draft = draft.slice(0, -1);
        else if (event.key === 'Escape') cancelDraft();
        else return;
        if (draft.length === 0) setIsDrawing(false);
        event.preventDefault();
        event.stopImmediatePropagation();
    };

    onDestroy(() => {
        setIsDrawing(false);
        cancelClassRequest();
    });

    // A click now closes the polygon. The preview edge snaps to the first vertex.
    const isAboutToClose = $derived(canClose && pointer !== null && isNearStart(pointer));
    const previewPoint = $derived(isAboutToClose ? draft[0] : pointer);
    const draftPath = $derived(
        draft.length > 0
            ? `M${[...draft, ...(previewPoint && !isPanning ? [previewPoint] : [])].map(([x, y]) => `${x},${y}`).join('L')}`
            : ''
    );
</script>

<svelte:window
    onkeydowncapture={onKeyDown}
    onkeyup={trackShift}
    onblur={() => (isShiftHeld = false)}
/>

{#if addPartTarget}
    <path
        d={polygonsToSvgPath(addPartTarget.polygon_details!.polygons)}
        fill={drawColor}
        fill-opacity="0.25"
        stroke={drawColor}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{/if}

{#if pendingPart}
    <path
        d={partToSvgPath(pendingPart)}
        fill={drawerStrokeColor}
        fill-opacity="0.15"
        stroke={drawerStrokeColor}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{/if}
{#if draft.length > 0}
    <path
        d={draftPath}
        fill="none"
        stroke={drawColor}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
    {#each draft as [x, y], index (index)}
        <circle
            cx={x}
            cy={y}
            r={VERTEX_RADIUS_PX / scale}
            fill={index === 0 && !isAboutToClose ? drawColor : 'white'}
            stroke={drawColor}
            stroke-width="1.5"
            vector-effect="non-scaling-stroke"
            pointer-events="none"
        />
    {/each}
{/if}
<SampleAnnotationRect
    bind:interactionRect
    cursor={isAboutToClose ? 'pointer' : addPartTarget ? 'copy' : 'crosshair'}
    pointerEvents={isPanning ? 'none' : 'all'}
    onpointermove={onPointerMove}
    {sample}
/>
