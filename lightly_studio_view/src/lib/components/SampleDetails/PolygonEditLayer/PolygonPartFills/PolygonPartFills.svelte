<script lang="ts">
    import { untrack } from 'svelte';
    import type { PolygonParts } from '#lib/utils/index.ts';
    import { polygonPartToSvgPath } from '#lib/components/SampleAnnotation/utils.ts';
    import { attachDrag } from '../attachDrag';
    import { createFillDrag, type PolygonDragCallbacks } from '../createPolygonEditDrags';

    const UNSELECTED_PART_FILL_OPACITY = 0.15;

    interface Props {
        parts: PolygonParts;
        /** null when the whole polygon is selected. */
        selectedPartIndex: number | null;
        colorStroke: string;
        colorFill: string;
        /** The custom alpha of the class, 1 without one. */
        fillAlpha: number;
        isInteractive: boolean;
        dragCallbacks: PolygonDragCallbacks;
        onSelectPart: (partIndex: number) => void;
    }

    const {
        parts,
        selectedPartIndex,
        colorStroke,
        colorFill,
        fillAlpha,
        isInteractive,
        dragCallbacks,
        onSelectPart
    }: Props = $props();

    const isSelected = (partIndex: number) =>
        selectedPartIndex === null || partIndex === selectedPartIndex;
    const isAnnotationLevel = $derived(selectedPartIndex === null);
    const unselectedPartFillOpacity = $derived(UNSELECTED_PART_FILL_OPACITY * fillAlpha);

    // At the annotation level a fill drag moves the whole polygon. At the part or vertex level it
    // moves its own part, and a drag on another part first selects that part, as a click would.
    // The drag reads the selection when it starts: a new drag behavior on the element would drop
    // the touch listeners of a running drag.
    const createPartDrag = (partIndex: number, movedPartIndex: number | null) =>
        untrack(() => {
            // A click on another part ends with that part selected, not toggled back.
            let hasSelectedOnStart = false;
            return createFillDrag(
                {
                    ...dragCallbacks,
                    onStart: () => {
                        hasSelectedOnStart =
                            selectedPartIndex !== null && partIndex !== selectedPartIndex;
                        if (hasSelectedOnStart) onSelectPart(partIndex);
                        dragCallbacks.onStart();
                    },
                    onClick: () => {
                        if (!hasSelectedOnStart) onSelectPart(partIndex);
                    }
                },
                movedPartIndex
            );
        });
</script>

{#each parts as part, partIndex (partIndex)}
    <path
        d={polygonPartToSvgPath(part)}
        fill-rule="evenodd"
        fill={colorFill}
        fill-opacity={isSelected(partIndex) ? 0 : unselectedPartFillOpacity}
        stroke={colorStroke}
        stroke-width="2"
        vector-effect="non-scaling-stroke"
        pointer-events={isInteractive ? 'all' : 'none'}
        style:cursor="move"
        data-testid="polygon-part-fill"
        {@attach attachDrag(createPartDrag(partIndex, isAnnotationLevel ? null : partIndex))}
    />
{/each}
