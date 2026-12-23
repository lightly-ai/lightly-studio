<script lang="ts">
    import type { PolygonParts } from '#lib/utils/index.ts';
    import type { PolygonDragCallbacks } from '../createPolygonEditDrags';
    import PolygonEdgeSplitHandle from '../PolygonEdgeSplitHandle/PolygonEdgeSplitHandle.svelte';

    interface Props {
        parts: PolygonParts;
        /** null shows the edges of every part. */
        selectedPartIndex: number | null;
        scale: number;
        colorStroke: string;
        isInteractive: boolean;
        dragCallbacks: PolygonDragCallbacks;
        onInsertVertex: (partIndex: number, vertexIndex: number) => void;
    }

    const {
        parts,
        selectedPartIndex,
        scale,
        colorStroke,
        isInteractive,
        dragCallbacks,
        onInsertVertex
    }: Props = $props();
</script>

{#each parts as part, partIndex (partIndex)}
    {#if selectedPartIndex === null || partIndex === selectedPartIndex}
        {#each part as start, edgeStartIndex (edgeStartIndex)}
            <PolygonEdgeSplitHandle
                {start}
                end={part[(edgeStartIndex + 1) % part.length]}
                {partIndex}
                {edgeStartIndex}
                {scale}
                {colorStroke}
                {isInteractive}
                {dragCallbacks}
                {onInsertVertex}
            />
        {/each}
    {/if}
{/each}
