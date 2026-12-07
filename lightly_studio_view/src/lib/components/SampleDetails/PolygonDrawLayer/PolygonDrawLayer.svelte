<script lang="ts">
    import { onDestroy } from 'svelte';
    import { pointer, select } from 'd3-selection';
    import { page } from '$app/state';
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { polygonsToSvgPath } from '$lib/components/SampleAnnotation/utils';
    import { useAnnotationLabelContext, usePendingBoxClass, usePostHog } from '$lib/hooks';
    import { clampPoint, type PolygonPoint } from '$lib/utils';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import type { PendingChange } from '../pendingChange';
    import { DRAWN_SHAPE_FILL } from '../drawnShape';
    import PolygonDraftPreview from './PolygonDraftPreview/PolygonDraftPreview.svelte';
    import { createPolygonDrawDrag } from './createPolygonDrawDrag';
    import { canClosePolygon, isClosingClick } from './polygonDraft';
    import { usePolygonCreate } from './usePolygonCreate/usePolygonCreate.svelte';
    import { usePolygonDraft } from './usePolygonDraft';

    interface Props {
        sample: { width: number; height: number; annotations: AnnotationView[] };
        sampleId: string;
        collectionId: string;
        scale: number;
        drawerStrokeColor: string;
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
        refetch,
        interactionRect = $bindable(),
        isPanning,
        onCreatePendingChange
    }: Props = $props();

    const { draft, start, addVertex, removeLastVertex, cancel } = usePolygonDraft();
    const { setAnnotationId, setIsDrawing } = useAnnotationLabelContext();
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

    const toImagePoint = ([x, y]: [number, number]) => clampPoint([x, y], sample);

    const close = () => {
        if (!$draft || !canClosePolygon($draft.vertices)) return;
        const closedVertices = $draft.vertices;
        cancel();
        void createPolygon(closedVertices);
    };

    const startDraft = (point: PolygonPoint) => {
        start(point, sampleId, null);
        setAnnotationId(null);
        cancelClassRequest();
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

    $effect(() => setIsDrawing($draft !== null));
    onDestroy(() => setIsDrawing(false));

    // A derived changes only with the value, so a new props object with the same sample keeps the
    // draft.
    const draftSampleId = $derived(sampleId);
    // A draft belongs to one sample. The cleanup also runs on unmount.
    $effect(() => {
        void draftSampleId;
        return cancel;
    });
</script>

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
    cursor={wouldClose ? 'pointer' : 'crosshair'}
    pointerEvents={isPanning ? 'none' : 'all'}
    onpointermove={(event) => (hoverPoint = toImagePoint(pointer(event, interactionRect)))}
    onpointerleave={() => (hoverPoint = null)}
/>
