<script lang="ts">
    import { SampleAnnotationSegmentationRLE } from '$lib/components';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { useHideAnnotations } from '$lib/hooks/useHideAnnotations';
    import { getLabelColor } from '$lib/utils';
    import type { PendingMask } from '../applyMaskEdits';

    interface Props {
        pendingMasks: PendingMask[];
        /** The width of the image. */
        width: number;
    }

    const { pendingMasks, width }: Props = $props();

    const { context: annotationLabelContext } = useAnnotationLabelContext();
    const { customLabelColorsStore } = useCustomLabelColors();
    const { maskOpacity } = useGlobalStorage();
    const { isHidden } = useHideAnnotations();

    // The tool draws the preview of the annotation it draws on.
    const isBeingDrawn = (mask: PendingMask) =>
        !!annotationLabelContext.isDrawing && mask.id === annotationLabelContext.annotationId;
    const shownMasks = $derived(
        $isHidden ? [] : pendingMasks.filter((mask) => !isBeingDrawn(mask))
    );
    // A pending mask takes its class color, like the tool preview, also when colored by source.
    // The opacity of a saved mask, see SampleAnnotation.
    const opacityOf = (labelName: string) =>
        ($customLabelColorsStore[labelName]?.alpha ?? 1) * $maskOpacity;
</script>

{#each shownMasks as mask (mask.id)}
    <SampleAnnotationSegmentationRLE
        segmentation={mask.rle}
        {width}
        colorFill={getLabelColor($customLabelColorsStore, mask.labelName)}
        opacity={opacityOf(mask.labelName)}
    />
{/each}
