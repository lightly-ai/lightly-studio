<script lang="ts">
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { isDeleteKey } from '$lib/utils';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { createPolygonDrags, type PolygonSelection } from './createPolygonDrags';
    import {
        deletePart,
        deleteVertex,
        partToSvgPath,
        projectOntoSegment,
        type Point,
        type Polygons
    } from './polygonGeometry';
    import { usePolygonEdits } from './usePolygonEdits';

    interface Props {
        annotation: AnnotationView;
        collectionId: string;
        image: { width: number; height: number };
        scale: number;
        color: string;
        refetch: () => void;
        // The handles let clicks through, for example to the Polygon tool while it draws.
        isInert?: boolean;
    }

    const {
        annotation,
        collectionId,
        image,
        scale,
        color,
        refetch,
        isInert = false
    }: Props = $props();

    const VERTEX_RADIUS_PX = 5;
    const UNSELECTED_PART_FILL_OPACITY = 0.15;
    const EDGE_HOVER_WIDTH_PX = 12;

    const getSavedPolygons = () => annotation.polygon_details?.polygons ?? [];
    let polygons = $state<Polygons>(getSavedPolygons());
    let selection = $state<PolygonSelection>({ part: null, vertex: null });
    // A part can be selected only when there are several. A single part is the annotation.
    const setSelection = (next: PolygonSelection) => {
        const isSinglePartLevel = polygons.length === 1 && next.vertex === null;
        selection = isSinglePartLevel ? { part: null, vertex: null } : next;
    };
    const hasSelectedPart = $derived(selection.part !== null);
    // A refetch brings the saved geometry, or the reverted one after an undo.
    $effect(() => {
        polygons = getSavedPolygons();
    });

    const { savePolygons } = usePolygonEdits({
        getAnnotation: () => annotation,
        getCollectionId: () => collectionId,
        refetch: () => refetch()
    });

    const { setIsMovingAnnotation } = useAnnotationLabelContext();

    // The point under the pointer, projected onto the hovered edge. A drag from it adds a vertex.
    let splitPoint = $state<{ part: number; edge: number; point: Point } | null>(null);
    let isMoving = $state(false);

    const setIsMoving = (next: boolean) => {
        isMoving = next;
        splitPoint = null;
        setIsMovingAnnotation(next);
    };

    const toImagePoint = (event: PointerEvent): Point => {
        const node = event.currentTarget as SVGGraphicsElement;
        const screenToImage = node.getScreenCTM()!.inverse();
        const { x, y } = new DOMPoint(event.clientX, event.clientY).matrixTransform(screenToImage);
        return [x, y];
    };

    const showSplitPoint = (event: PointerEvent, part: number, edge: number) => {
        if (isMoving) return;
        const vertices = polygons[part];
        const start = vertices[edge];
        const end = vertices[(edge + 1) % vertices.length];
        splitPoint = { part, edge, point: projectOntoSegment(toImagePoint(event), start, end) };
    };

    const commit = (next: Polygons) => {
        polygons = next;
        void savePolygons(next);
    };

    const { vertexDrag, splitPointDrag, partDrag } = createPolygonDrags({
        getPolygons: () => polygons,
        setPolygons: (next) => (polygons = next),
        getSelection: () => selection,
        setSelection,
        getImage: () => image,
        onCommit: commit,
        onMoveChange: setIsMoving
    });

    const deleteSelection = () => {
        const { part, vertex } = selection;
        if (part === null) return false;
        if (vertex === null) {
            commit(deletePart(polygons, part));
            setSelection({ part: null, vertex: null });
            return true;
        }
        const next = deleteVertex(polygons, part, vertex);
        const isPartDeleted = next.length < polygons.length;
        commit(next);
        setSelection(isPartDeleted ? { part: null, vertex: null } : { part, vertex: null });
        return true;
    };

    const selectParentLevel = () => {
        const { part, vertex } = selection;
        if (part === null) return false;
        setSelection(vertex === null ? { part: null, vertex: null } : { part, vertex: null });
        return true;
    };

    // Capture phase, so the vertex or part level handles the key before the annotation does.
    const onKeyDown = (event: KeyboardEvent) => {
        const isHandled =
            (isDeleteKey(event) && deleteSelection()) ||
            (event.key === 'Escape' && selectParentLevel());
        if (!isHandled) return;
        event.preventDefault();
        event.stopImmediatePropagation();
    };
</script>

<svelte:window onkeydowncapture={onKeyDown} />

<g data-testid="polygon-edit-layer" class:inert={isInert}>
    {#each polygons as part, partIndex (partIndex)}
        {@const isSelectedPart = selection.part === partIndex}
        <!-- While a part is selected, the other parts keep their fill to stand apart from it. -->
        <path
            use:partDrag
            data-part={partIndex}
            d={partToSvgPath(part)}
            fill={hasSelectedPart && !isSelectedPart ? color : 'none'}
            fill-opacity={UNSELECTED_PART_FILL_OPACITY}
            pointer-events="all"
            stroke={color}
            stroke-width="2"
            vector-effect="non-scaling-stroke"
            style:cursor="move"
        />
    {/each}
    {#each polygons as part, partIndex (partIndex)}
        {#each part as vertex, vertexIndex (vertexIndex)}
            {@const nextVertex = part[(vertexIndex + 1) % part.length]}
            {@const isHovered = splitPoint?.part === partIndex && splitPoint?.edge === vertexIndex}
            <g
                role="presentation"
                onpointermove={(event) => showSplitPoint(event, partIndex, vertexIndex)}
                onpointerleave={() => (splitPoint = null)}
            >
                <line
                    use:partDrag
                    data-part={partIndex}
                    x1={vertex[0]}
                    y1={vertex[1]}
                    x2={nextVertex[0]}
                    y2={nextVertex[1]}
                    stroke="transparent"
                    stroke-width={EDGE_HOVER_WIDTH_PX}
                    vector-effect="non-scaling-stroke"
                    style:cursor="move"
                />
                {#if isHovered && splitPoint}
                    <circle
                        use:splitPointDrag
                        data-part={partIndex}
                        data-vertex={vertexIndex}
                        cx={splitPoint.point[0]}
                        cy={splitPoint.point[1]}
                        r={VERTEX_RADIUS_PX / scale}
                        fill="white"
                        stroke={color}
                        stroke-width="2"
                        vector-effect="non-scaling-stroke"
                        style:cursor="copy"
                    />
                {/if}
            </g>
        {/each}
        {#each part as [x, y], vertexIndex (vertexIndex)}
            {@const isSelectedVertex =
                selection.part === partIndex && selection.vertex === vertexIndex}
            <circle
                use:vertexDrag
                data-part={partIndex}
                data-vertex={vertexIndex}
                cx={x}
                cy={y}
                r={VERTEX_RADIUS_PX / scale}
                fill={isSelectedVertex ? color : 'white'}
                stroke={color}
                stroke-width="2"
                vector-effect="non-scaling-stroke"
                style:cursor="pointer"
            />
        {/each}
    {/each}
</g>

<style>
    /* Overrides the pointer-events attributes of the handles. */
    .inert * {
        pointer-events: none;
    }
</style>
