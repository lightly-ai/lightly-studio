<script lang="ts">
    import { pointer } from 'd3-selection';
    import { untrack } from 'svelte';
    import { projectOntoSegment, type PolygonPoint } from '$lib/utils';
    import { attachDrag } from '../attachDrag';
    import { createSplitDrag, type PolygonDragCallbacks } from '../createPolygonEditDrags';
    import { VERTEX_RADIUS_PX } from '../polygonHandleSizes';

    const EDGE_HOVER_WIDTH_PX = 12;
    const SPLIT_POINT_OPACITY = 0.7;

    interface Props {
        start: PolygonPoint;
        end: PolygonPoint;
        partIndex: number;
        edgeStartIndex: number;
        scale: number;
        colorStroke: string;
        isInteractive: boolean;
        dragCallbacks: PolygonDragCallbacks;
        /** Runs after the save of the inserted vertex starts. */
        onInsertVertex: (partIndex: number, vertexIndex: number) => void;
    }

    const {
        start,
        end,
        partIndex,
        edgeStartIndex,
        scale,
        colorStroke,
        isInteractive,
        dragCallbacks,
        onInsertVertex
    }: Props = $props();

    let splitPoint = $state<PolygonPoint | null>(null);
    let isDragging = $state(false);
    const shownSplitPoint = $derived(isInteractive && !isDragging ? splitPoint : null);

    const showSplitPoint = (event: PointerEvent & { currentTarget: SVGLineElement }) => {
        splitPoint = projectOntoSegment(start, end, pointer(event, event.currentTarget));
    };

    // The drag starts on the hover target, so the whole edge width starts a split. Untracked: a
    // new drag behavior on the element would drop the touch listeners of a running drag.
    const splitDrag = untrack(() =>
        createSplitDrag(
            {
                ...dragCallbacks,
                onStart: () => {
                    isDragging = true;
                    dragCallbacks.onStart();
                },
                onCommit: (previous, next, edit) => {
                    dragCallbacks.onCommit(previous, next, edit);
                    onInsertVertex(partIndex, edgeStartIndex + 1);
                },
                onEnd: () => {
                    isDragging = false;
                    splitPoint = null;
                    dragCallbacks.onEnd();
                }
            },
            partIndex,
            edgeStartIndex
        )
    );
</script>

<line
    x1={start[0]}
    y1={start[1]}
    x2={end[0]}
    y2={end[1]}
    stroke="transparent"
    role="presentation"
    stroke-width={EDGE_HOVER_WIDTH_PX / scale}
    pointer-events={isInteractive ? 'stroke' : 'none'}
    data-testid="polygon-edge-split-target"
    onpointermove={showSplitPoint}
    onpointerleave={() => (splitPoint = null)}
    {@attach attachDrag(splitDrag)}
/>
{#if shownSplitPoint}
    <circle
        cx={shownSplitPoint[0]}
        cy={shownSplitPoint[1]}
        r={VERTEX_RADIUS_PX / scale}
        fill="white"
        stroke={colorStroke}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        opacity={SPLIT_POINT_OPACITY}
        pointer-events="none"
        data-testid="polygon-split-point"
    />
{/if}
