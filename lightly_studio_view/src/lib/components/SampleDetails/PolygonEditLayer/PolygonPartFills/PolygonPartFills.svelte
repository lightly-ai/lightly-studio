<script lang="ts">
    import { untrack } from 'svelte';
    import type { PolygonParts } from '$lib/utils';
    import { polygonsToSvgPath } from '$lib/components/SampleAnnotation/utils';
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
    const isAnnotationLevel = $derived(selectedPartIndex === null);

    // At the annotation level a fill drag moves the whole polygon. At the part or vertex level it
    // moves its own part, and a drag on another part first selects that part, as a click would.
    // The drag reads the selection when it starts: a new drag behavior on the element would drop
    // the touch listeners of a running drag.
    const createPartDrag = (partIndex: number, isWholePolygon: boolean) =>
        untrack(() => {
            const isOtherPart = () => selectedPartIndex !== null && partIndex !== selectedPartIndex;
            return createFillDrag(
                {
                    ...dragCallbacks,
                    onStart: () => {
                        if (isOtherPart()) onSelectPart(partIndex);
                        dragCallbacks.onStart();
                    },
                    onClick: () => {
                        if (!isOtherPart()) onSelectPart(partIndex);
                    }
                },
                isWholePolygon ? null : partIndex
            );
        });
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
        {@attach attachDrag(createPartDrag(partIndex, isAnnotationLevel))}
    />
{/each}
