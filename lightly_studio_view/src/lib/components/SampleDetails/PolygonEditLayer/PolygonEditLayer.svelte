<script lang="ts">
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { isDeleteKey } from '$lib/utils';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { createPolygonDrags, type PolygonSelection } from './createPolygonDrags';
    import {
        deletePart,
        deleteVertex,
        midpoint,
        partToSvgPath,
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
    }

    const { annotation, collectionId, image, scale, color, refetch }: Props = $props();

    const VERTEX_RADIUS_PX = 5;
    const MIDPOINT_RADIUS_PX = 4;

    const getSavedPolygons = () => annotation.polygon_details?.polygons ?? [];
    let polygons = $state<Polygons>(getSavedPolygons());
    let selection = $state<PolygonSelection>({ part: null, vertex: null });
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

    const commit = (next: Polygons) => {
        polygons = next;
        void savePolygons(next);
    };

    const { vertexDrag, midpointDrag, partDrag } = createPolygonDrags({
        getPolygons: () => polygons,
        setPolygons: (next) => (polygons = next),
        getSelection: () => selection,
        setSelection: (next) => (selection = next),
        getImage: () => image,
        onCommit: commit,
        onMoveChange: setIsMovingAnnotation
    });

    const deleteSelection = () => {
        const { part, vertex } = selection;
        if (part === null) return false;
        if (vertex === null) {
            commit(deletePart(polygons, part));
            selection = { part: null, vertex: null };
            return true;
        }
        const next = deleteVertex(polygons, part, vertex);
        const isPartDeleted = next.length < polygons.length;
        commit(next);
        selection = isPartDeleted ? { part: null, vertex: null } : { part, vertex: null };
        return true;
    };

    const selectParentLevel = () => {
        const { part, vertex } = selection;
        if (part === null) return false;
        selection = vertex === null ? { part: null, vertex: null } : { part, vertex: null };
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

<g data-testid="polygon-edit-layer">
    {#each polygons as part, partIndex (partIndex)}
        {@const isSelectedPart = selection.part === partIndex}
        <path
            use:partDrag
            data-part={partIndex}
            d={partToSvgPath(part)}
            fill={color}
            fill-opacity={isSelectedPart ? 0.35 : 0.15}
            stroke={color}
            stroke-width={isSelectedPart ? 3 : 2}
            vector-effect="non-scaling-stroke"
            style:cursor="move"
        />
    {/each}
    {#each polygons as part, partIndex (partIndex)}
        {#each part as vertex, vertexIndex (vertexIndex)}
            {@const [mx, my] = midpoint(vertex, part[(vertexIndex + 1) % part.length])}
            <circle
                use:midpointDrag
                data-part={partIndex}
                data-vertex={vertexIndex}
                cx={mx}
                cy={my}
                r={MIDPOINT_RADIUS_PX / scale}
                fill="white"
                fill-opacity="0.6"
                stroke={color}
                stroke-width="1"
                vector-effect="non-scaling-stroke"
                style:cursor="copy"
            />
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
