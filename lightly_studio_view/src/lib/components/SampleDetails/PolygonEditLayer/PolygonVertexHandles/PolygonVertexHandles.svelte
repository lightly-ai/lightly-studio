<script lang="ts">
    import { untrack } from 'svelte';
    import type { PolygonParts, PolygonSelection } from '#lib/utils/index.ts';
    import { attachDrag } from '../attachDrag';
    import { createVertexDrag, type PolygonDragCallbacks } from '../createPolygonEditDrags';
    import { VERTEX_RADIUS_PX } from '../polygonHandleSizes';

    type SelectedVertex = Pick<
        Extract<PolygonSelection, { level: 'vertex' }>,
        'partIndex' | 'vertexIndex'
    >;

    interface Props {
        parts: PolygonParts;
        /** null shows the handles of every part. */
        selectedPartIndex: number | null;
        selectedVertex: SelectedVertex | null;
        scale: number;
        colorStroke: string;
        isInteractive: boolean;
        dragCallbacks: PolygonDragCallbacks;
        onSelectVertex: (partIndex: number, vertexIndex: number) => void;
    }

    const {
        parts,
        selectedPartIndex,
        selectedVertex,
        scale,
        colorStroke,
        isInteractive,
        dragCallbacks,
        onSelectVertex
    }: Props = $props();

    const radius = $derived(VERTEX_RADIUS_PX / scale);

    const isSelected = (partIndex: number, vertexIndex: number) =>
        selectedVertex?.partIndex === partIndex && selectedVertex.vertexIndex === vertexIndex;

    // The drag starts on pointer down, also for a click, so it selects the vertex. Untracked: a
    // new drag behavior on the element would drop the touch listeners of a running drag.
    const createHandleDrag = (partIndex: number, vertexIndex: number) =>
        untrack(() =>
            createVertexDrag(
                {
                    ...dragCallbacks,
                    onStart: () => {
                        onSelectVertex(partIndex, vertexIndex);
                        dragCallbacks.onStart();
                    }
                },
                partIndex,
                vertexIndex
            )
        );
</script>

{#each parts as part, partIndex (partIndex)}
    {#if selectedPartIndex === null || partIndex === selectedPartIndex}
        {#each part as [x, y], vertexIndex (vertexIndex)}
            <circle
                cx={x}
                cy={y}
                r={radius}
                fill={isSelected(partIndex, vertexIndex) ? colorStroke : 'white'}
                stroke={colorStroke}
                stroke-width="2"
                vector-effect="non-scaling-stroke"
                pointer-events={isInteractive ? 'all' : 'none'}
                style:cursor="pointer"
                data-testid="polygon-vertex-handle"
                {@attach attachDrag(createHandleDrag(partIndex, vertexIndex))}
            />
        {/each}
    {/if}
{/each}
