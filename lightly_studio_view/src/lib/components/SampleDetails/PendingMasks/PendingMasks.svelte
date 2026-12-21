<script lang="ts">
    import { SampleAnnotationSegmentationRLE } from '$lib/components';
    import { getAnnotationColors } from '$lib/components/SampleAnnotation/utils';
    import { useAnnotationLabelContext } from '$lib/contexts/SampleDetailsAnnotation.svelte';
    import { useCustomSourceColors } from '$lib/hooks';
    import { useAnnotationCollectionsFilter } from '$lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import { useHideAnnotations } from '$lib/hooks/useHideAnnotations';
    import type { PendingMask } from '../applyMaskEdits';

    interface Props {
        pendingMasks: PendingMask[];
        /** The width of the image. */
        width: number;
        colorBySource: boolean;
    }

    const { pendingMasks, width, colorBySource }: Props = $props();

    const { context: annotationLabelContext } = useAnnotationLabelContext();
    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();
    const { collectionIdToName } = useAnnotationCollectionsFilter();
    const { maskOpacity } = useGlobalStorage();
    const { isHidden } = useHideAnnotations();

    // The tool draws the preview of the annotation it draws on.
    const isBeingDrawn = (mask: PendingMask) =>
        !!annotationLabelContext.isDrawing && mask.id === annotationLabelContext.annotationId;
    const shownMasks = $derived(
        $isHidden ? [] : pendingMasks.filter((mask) => !isBeingDrawn(mask))
    );
    // The colors and opacity of the saved mask, see SampleAnnotation. A mask whose source is not
    // known yet takes the color of its class.
    const colorsOf = ({ labelName, collectionId }: PendingMask) =>
        getAnnotationColors(
            {
                annotation_label: { annotation_label_name: labelName },
                annotation_collection_id: collectionId ?? ''
            },
            {
                colorBySource: colorBySource && collectionId !== null,
                collectionIdToName: $collectionIdToName,
                customLabelColors: $customLabelColorsStore,
                customSourceColors: $customSourceColorsStore,
                highlight: 'auto'
            }
        );
</script>

{#each shownMasks as mask (mask.id)}
    {@const { colorFill, customAlpha } = colorsOf(mask)}
    <SampleAnnotationSegmentationRLE
        segmentation={mask.rle}
        {width}
        {colorFill}
        opacity={(customAlpha ?? 1) * $maskOpacity}
    />
{/each}
