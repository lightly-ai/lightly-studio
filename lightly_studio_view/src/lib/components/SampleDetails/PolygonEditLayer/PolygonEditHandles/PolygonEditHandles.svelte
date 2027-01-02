<script lang="ts">
    import type { PolygonParts, PolygonSelection } from '#lib/utils/index.ts';
    import type { PolygonDragCallbacks } from '../createPolygonEditDrags';
    import PolygonEdgeSplitHandles from '../PolygonEdgeSplitHandles/PolygonEdgeSplitHandles.svelte';
    import PolygonPartFills from '../PolygonPartFills/PolygonPartFills.svelte';
    import PolygonVertexHandles from '../PolygonVertexHandles/PolygonVertexHandles.svelte';

    interface Props {
        parts: PolygonParts;
        selection: PolygonSelection;
        scale: number;
        colorStroke: string;
        colorFill: string;
        /** The custom alpha of the class, 1 without one. */
        fillAlpha: number;
        isInteractive: boolean;
        dragCallbacks: PolygonDragCallbacks;
        onSelectPart: (partIndex: number) => void;
        onSelectVertex: (partIndex: number, vertexIndex: number) => void;
    }

    const {
        parts,
        selection,
        scale,
        colorStroke,
        colorFill,
        fillAlpha,
        isInteractive,
        dragCallbacks,
        onSelectPart,
        onSelectVertex
    }: Props = $props();

    const selectedPartIndex = $derived(
        selection.level === 'annotation' ? null : selection.partIndex
    );
    const selectedVertex = $derived(selection.level === 'vertex' ? selection : null);
</script>

<PolygonPartFills
    {parts}
    {selectedPartIndex}
    {colorStroke}
    {colorFill}
    {fillAlpha}
    {isInteractive}
    {dragCallbacks}
    {onSelectPart}
/>
<PolygonEdgeSplitHandles
    {parts}
    {selectedPartIndex}
    {scale}
    {colorStroke}
    {isInteractive}
    {dragCallbacks}
    onInsertVertex={onSelectVertex}
/>
<PolygonVertexHandles
    {parts}
    {selectedPartIndex}
    {selectedVertex}
    {scale}
    {colorStroke}
    {isInteractive}
    {dragCallbacks}
    {onSelectVertex}
/>
