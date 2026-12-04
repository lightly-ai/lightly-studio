<script lang="ts">
    import type { PolygonParts } from '$lib/utils';
    import { polygonsToSvgPath } from '../../../SampleAnnotation/utils';
    import { attachDrag } from '../attachDrag';
    import { createFillDrag, type PolygonDragCallbacks } from '../createPolygonEditDrags';

    const UNSELECTED_PART_FILL_OPACITY = 0.15;

    interface Props {
        parts: PolygonParts;
        /** null when the whole polygon is selected. */
        selectedPartIndex: number | null;
        colorStroke: string;
        colorFill: string;
        isInteractive: boolean;
        dragCallbacks: PolygonDragCallbacks;
        onSelectPart: (partIndex: number) => void;
    }

    const {
        parts,
        selectedPartIndex,
        colorStroke,
        colorFill,
        isInteractive,
        dragCallbacks,
        onSelectPart
    }: Props = $props();

    const isSelected = (partIndex: number) =>
        selectedPartIndex === null || partIndex === selectedPartIndex;

    // A drag of the selected part's fill moves the part; any other fill moves the whole polygon.
    const createPartDrag = (partIndex: number) =>
        createFillDrag(
            { ...dragCallbacks, onClick: () => onSelectPart(partIndex) },
            partIndex === selectedPartIndex ? partIndex : null
        );
</script>

{#each parts as part, partIndex (partIndex)}
    <path
        d={polygonsToSvgPath([part])}
        fill={colorFill}
        fill-opacity={isSelected(partIndex) ? 0 : UNSELECTED_PART_FILL_OPACITY}
        stroke={isSelected(partIndex) ? 'hsl(var(--primary))' : colorStroke}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        pointer-events={isInteractive ? 'all' : 'none'}
        data-testid="polygon-part-fill"
        {@attach attachDrag(createPartDrag(partIndex))}
    />
{/each}
