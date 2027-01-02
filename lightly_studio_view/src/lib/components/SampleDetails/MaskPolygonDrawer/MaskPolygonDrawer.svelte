<script lang="ts">
    import { pointer, select } from 'd3-selection';
    import {
        clampPoint,
        isOverlayTarget,
        isTextInputTarget,
        type PolygonPoint
    } from '#lib/utils/index.ts';
    import SampleAnnotationRect from '../SampleAnnotationRect/SampleAnnotationRect.svelte';
    import PolygonDraftPreview from '../PolygonDrawLayer/PolygonDraftPreview/PolygonDraftPreview.svelte';
    import { createPolygonDrawDrag } from '../PolygonDrawLayer/createPolygonDrawDrag';
    import { canClosePolygon, isClosingClick } from '../PolygonDrawLayer/polygonDraft';

    interface Props {
        sample: { width: number; height: number };
        /** A draft belongs to one sample. */
        sampleId: string;
        /** A draft belongs to one mask, null for a new mask. */
        targetAnnotationId: string | null;
        scale: number;
        strokeColor: string;
        /** The fill of the area that the polygon adds or cuts out. */
        fillColor: string;
        interactionRect?: SVGRectElement | null;
        /** During a Space pan the pointer input goes to the zoomable container. */
        isPanning: boolean;
        /** Returns false to block a new polygon. */
        canStart?: () => boolean;
        onStart?: () => void;
        onComplete: (vertices: PolygonPoint[]) => void;
        /** Runs when a draft ends without a polygon. */
        onCancel?: () => void;
    }

    let {
        sample,
        sampleId,
        targetAnnotationId,
        scale,
        strokeColor,
        fillColor,
        interactionRect = $bindable(),
        isPanning,
        canStart = () => true,
        onStart,
        onComplete,
        onCancel
    }: Props = $props();

    let vertices = $state<PolygonPoint[] | null>(null);
    let hoverPoint = $state<PolygonPoint | null>(null);

    const draftVertices = $derived(vertices ?? []);
    const wouldClose = $derived(
        !isPanning && hoverPoint !== null && isClosingClick(draftVertices, hoverPoint, scale)
    );
    const edgeEnd = $derived(isPanning ? null : wouldClose ? draftVertices[0] : hoverPoint);
    const previewVertices = $derived(edgeEnd ? [...draftVertices, edgeEnd] : draftVertices);
    const fillPoints = $derived(previewVertices.map(([x, y]) => `${x},${y}`).join(' '));

    const toImagePoint = (position: [number, number]) => clampPoint(position, sample);

    const cancel = () => {
        if (!vertices) return;
        vertices = null;
        onCancel?.();
    };

    const close = () => {
        if (!vertices || !canClosePolygon(vertices)) return;
        const closedVertices = vertices;
        vertices = null;
        onComplete(closedVertices);
    };

    const startDraft = (point: PolygonPoint) => {
        if (!canStart()) return;
        vertices = [point];
        onStart?.();
    };

    const removeLastVertex = () => {
        if (vertices && vertices.length > 1) vertices = vertices.slice(0, -1);
        else cancel();
    };

    const dragBehavior = createPolygonDrawDrag({
        getVertices: () => vertices,
        getScale: () => scale,
        isEnabled: () => !isPanning,
        toImagePoint,
        startDraft,
        addVertex: (point) => (vertices = vertices && [...vertices, point]),
        close,
        onMove: (point) => (hoverPoint = point)
    });

    $effect(() => {
        if (!interactionRect) return;
        const rect = select(interactionRect);
        rect.call(dragBehavior.container(interactionRect));
        return () => {
            rect.on('.drag', null);
        };
    });

    const DRAFT_KEY_ACTIONS: Record<string, () => void> = {
        Enter: close,
        Backspace: removeLastVertex,
        Escape: cancel
    };

    // Capture phase, so the panel shortcuts behind the draft do not get the key.
    const handleKeyDown = (event: KeyboardEvent) => {
        if (!vertices || isTextInputTarget(event.target) || isOverlayTarget(event.target)) return;
        const action = DRAFT_KEY_ACTIONS[event.key];
        if (!action) return;
        event.preventDefault();
        event.stopPropagation();
        action();
    };

    // A derived changes only with the value, so a refetch or a new props object keeps the draft.
    const draftSampleId = $derived(sampleId);
    const draftTargetId = $derived(targetAnnotationId);
    $effect(() => {
        void draftSampleId;
        void draftTargetId;
        return cancel;
    });
</script>

<svelte:window onkeydowncapture={handleKeyDown} />
{#if vertices}
    <!-- Even-odd, as the saved mask, so a self-crossing polygon shows its holes. -->
    <polygon points={fillPoints} fill={fillColor} fill-rule="evenodd" pointer-events="none" />
    <PolygonDraftPreview vertices={draftVertices} {edgeEnd} {wouldClose} {scale} {strokeColor} />
{/if}
<SampleAnnotationRect
    bind:interactionRect
    {sample}
    cursor={wouldClose ? 'pointer' : 'crosshair'}
    pointerEvents={isPanning ? 'none' : 'all'}
    onpointermove={(event) => (hoverPoint = toImagePoint(pointer(event, interactionRect)))}
    onpointerleave={() => (hoverPoint = null)}
/>
