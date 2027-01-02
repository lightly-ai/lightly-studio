<script lang="ts">
    import type { PolygonPoint } from '#lib/utils/index.ts';
    import { DRAFT_VERTEX_RADIUS_PX } from '../polygonDraft';

    interface Props {
        vertices: PolygonPoint[];
        /** The end of the edge from the last vertex, null for no edge. */
        edgeEnd: PolygonPoint | null;
        /** Whether a click closes the polygon. */
        wouldClose: boolean;
        scale: number;
        strokeColor: string;
    }

    const { vertices, edgeEnd, wouldClose, scale, strokeColor }: Props = $props();

    const radius = $derived(DRAFT_VERTEX_RADIUS_PX / scale);
    const lastVertex = $derived(vertices[vertices.length - 1]);
    const toSvgPoints = (points: PolygonPoint[]) => points.map(([x, y]) => `${x},${y}`).join(' ');
</script>

<!-- No pointer events, so a click on a vertex or an edge reaches the interaction rect. -->
<g data-testid="polygon-draft-preview" pointer-events="none">
    <polyline
        points={toSvgPoints(vertices)}
        fill="none"
        stroke={strokeColor}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
    />
    {#if edgeEnd && lastVertex}
        <line
            x1={lastVertex[0]}
            y1={lastVertex[1]}
            x2={edgeEnd[0]}
            y2={edgeEnd[1]}
            stroke={strokeColor}
            stroke-width="2"
            vector-effect="non-scaling-stroke"
        />
    {/if}
    {#each vertices as [x, y], index (index)}
        <circle
            cx={x}
            cy={y}
            r={radius}
            fill={index === 0 && wouldClose ? 'white' : strokeColor}
            stroke={strokeColor}
            stroke-width="2"
            vector-effect="non-scaling-stroke"
            data-testid="polygon-draft-vertex"
        />
    {/each}
</g>
