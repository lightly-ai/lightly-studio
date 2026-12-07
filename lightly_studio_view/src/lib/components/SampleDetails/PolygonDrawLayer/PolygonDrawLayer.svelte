<script lang="ts">
    import { onDestroy } from 'svelte';
    import { pointer, select } from 'd3-selection';
    import { toast } from 'svelte-sonner';
    import { page } from '$app/state';
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { polygonsToSvgPath } from '$lib/components/SampleAnnotation/utils';
    import {
        useAnnotationLabelContext,
        usePendingBoxClass,
        usePolygonSelection,
        usePostHog,
        type SavePolygon
    } from '$lib/hooks';
    import { ANNOTATION_LEVEL, clampPoint, type PolygonPoint } from '$lib/utils';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import type { PendingChange } from '../pendingChange';
    import { DRAWN_SHAPE_FILL } from '../drawnShape';
    import PolygonDraftPreview from './PolygonDraftPreview/PolygonDraftPreview.svelte';
    import { createPolygonDrawDrag } from './createPolygonDrawDrag';
    import { canClosePolygon, getAddPartTarget, isClosingClick } from './polygonDraft';
    import { usePolygonCreate } from './usePolygonCreate/usePolygonCreate.svelte';
    import { usePolygonDraft } from './usePolygonDraft';

    interface Props {
        sample: { width: number; height: number; annotations: AnnotationView[] };
        sampleId: string;
        collectionId: string;
        scale: number;
        drawerStrokeColor: string;
        /** The shown annotations with their saved polygon edits. */
        annotations: AnnotationView[];
        save: SavePolygon;
        refetch: () => void;
        interactionRect?: SVGRectElement | null;
        /** During a Space pan the pointer input goes to the zoomable container. */
        isPanning: boolean;
        onCreatePendingChange?: (change: PendingChange) => void;
    }

    let {
        sample,
        sampleId,
        collectionId,
        scale,
        drawerStrokeColor,
        annotations,
        save,
        refetch,
        interactionRect = $bindable(),
        isPanning,
        onCreatePendingChange
    }: Props = $props();

    const PART_TARGET_DELETED_MESSAGE = 'The polygon was deleted. Draw the part again.';

    const { draft, isShiftHeld, setShiftHeld, start, addVertex, removeLastVertex, cancel } =
        usePolygonDraft();
    const { context, setAnnotationId, setIsDrawing, isAnnotationLocked } =
        useAnnotationLabelContext();
    const { set: setPolygonSelection } = usePolygonSelection();
    const { cancel: cancelClassRequest } = usePendingBoxClass();
    const { trackEvent } = usePostHog();
    const { pendingPolygons, createPolygon } = usePolygonCreate({
        getSampleId: () => sampleId,
        getCollectionId: () => collectionId,
        getAnnotations: () => sample.annotations,
        refetch: () => refetch(),
        onPendingChange: (change) => onCreatePendingChange?.(change)
    });

    let hoverPoint = $state<PolygonPoint | null>(null);
    const vertices = $derived($draft?.vertices ?? []);
    const wouldClose = $derived(
        !isPanning && hoverPoint !== null && isClosingClick(vertices, hoverPoint, scale)
    );
    const edgeEnd = $derived(isPanning ? null : wouldClose ? vertices[0] : hoverPoint);
    const addPartTargetId = $derived(
        getAddPartTarget({
            draft: $draft,
            isShiftHeld: $isShiftHeld,
            selected: annotations.find(
                (annotation) => annotation.sample_id === context.annotationId
            ),
            isLocked: isAnnotationLocked
        })
    );
    const cursor = $derived.by(() => {
        if (wouldClose) return 'pointer';
        return addPartTargetId ? 'copy' : 'crosshair';
    });

    const toImagePoint = ([x, y]: [number, number]) => clampPoint([x, y], sample);

    const addPart = (annotationId: string, part: PolygonPoint[]) => {
        const target = annotations.find((annotation) => annotation.sample_id === annotationId);
        // An undo can delete the polygon while its part is drawn.
        if (!target) {
            toast.error(PART_TARGET_DELETED_MESSAGE);
            return;
        }
        const previous = target.polygon_details?.polygons ?? [];
        setPolygonSelection(target.sample_id, ANNOTATION_LEVEL);
        void save({
            annotationId: target.sample_id,
            previous,
            next: [...previous, part],
            edit: 'add_part'
        });
    };

    const close = () => {
        if (!$draft || !canClosePolygon($draft.vertices)) return;
        const { vertices: closedVertices, addPartTo } = $draft;
        cancel();
        if (addPartTo) addPart(addPartTo, closedVertices);
        else void createPolygon(closedVertices);
    };

    const startDraft = (point: PolygonPoint, isShiftKeyDown: boolean) => {
        setShiftHeld(isShiftKeyDown);
        start(point, sampleId, addPartTargetId);
        cancelClassRequest();
        // A part keeps its polygon selected.
        if (addPartTargetId) return;
        setAnnotationId(null);
        trackEvent('annotation_draw_started', {
            collection_id: collectionId,
            tool: 'polygon',
            parent_sample_type: page.params.collection_type
        });
    };

    const dragBehavior = createPolygonDrawDrag({
        getVertices: () => $draft?.vertices ?? null,
        getScale: () => scale,
        isEnabled: () => !isPanning,
        toImagePoint,
        startDraft,
        addVertex,
        close,
        onMove: (point) => (hoverPoint = point)
    });

    $effect(() => {
        if (!interactionRect) return;
        const rect = select(interactionRect);
        // Drag positions are relative to the rect, as the hover position is.
        rect.call(dragBehavior.container(interactionRect));
        return () => {
            rect.on('.drag', null);
        };
    });

    /** Draft keys, also during a pan. Returns whether the layer used the key. */
    export const handleKeyDown = (event: KeyboardEvent): boolean => {
        if (!$draft) return false;
        switch (event.key) {
            case 'Enter':
                close();
                return true;
            case 'Backspace':
                removeLastVertex();
                return true;
            case 'Escape':
                cancel();
                return true;
            case 'Delete':
                // Used, so it does not delete the selected polygon while a part is drawn.
                return true;
            default:
                return false;
        }
    };

    // On the window, because Shift can be held before the layer mounts, and the edit layer above
    // the rect takes the pointer events. Only reads the modifier, so the key routing stays as is.
    const readShiftKey = (event: KeyboardEvent | PointerEvent) => setShiftHeld(event.shiftKey);

    $effect(() => setIsDrawing($draft !== null));
    onDestroy(() => {
        setIsDrawing(false);
        setShiftHeld(false);
    });

    // A derived changes only with the value, so a new props object with the same sample keeps the
    // draft.
    const draftSampleId = $derived(sampleId);
    // A draft belongs to one sample. The cleanup also runs on unmount.
    $effect(() => {
        void draftSampleId;
        return cancel;
    });
</script>

<svelte:window
    onkeydowncapture={readShiftKey}
    onkeyupcapture={readShiftKey}
    onpointermovecapture={readShiftKey}
    onpointerdowncapture={readShiftKey}
    onblur={() => setShiftHeld(false)}
/>
{#each $pendingPolygons as pending (pending.token)}
    <path
        data-testid="pending-polygon"
        d={polygonsToSvgPath([pending.shape])}
        fill={DRAWN_SHAPE_FILL}
        stroke={drawerStrokeColor}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{/each}
{#if $draft}
    <PolygonDraftPreview
        {vertices}
        {edgeEnd}
        {wouldClose}
        {scale}
        strokeColor={drawerStrokeColor}
    />
{/if}
<SampleAnnotationRect
    bind:interactionRect
    {sample}
    {cursor}
    pointerEvents={isPanning ? 'none' : 'all'}
    onpointermove={(event) => (hoverPoint = toImagePoint(pointer(event, interactionRect)))}
    onpointerleave={() => (hoverPoint = null)}
/>
