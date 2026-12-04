<script lang="ts">
    import type { ImageView } from '$lib/api/lightly_studio_local';
    import SampleClassificationPills from '$lib/components/SampleClassificationPills/SampleClassificationPills.svelte';
    import SampleValueBadge from '$lib/components/SampleValueBadge/SampleValueBadge.svelte';
    import { hasValueBadge } from '$lib/components/SampleValueBadge/SampleValueBadge.helpers';
    import TileFieldChips from '$lib/components/TileFieldChips/TileFieldChips.svelte';
    import { getImageTileChips } from '$lib/components/TileFieldChips/getTileChips';
    import { useTileFieldsEnabled } from '$lib/hooks/useTileFields/useTileFields';
    import { useAnnotationCollectionsFilter } from '$lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import { useCustomSourceColors } from '$lib/hooks/useCustomSourceColors';
    import { useImageFilters } from '$lib/hooks/useImageFilters/useImageFilters';
    import { useSettings } from '$lib/hooks/useSettings';
    import { SampleAnnotations, SampleImage } from '..';
    import type { SampleImageObjectFit } from '../SampleImage/types';

    const {
        sample,
        objectFit,
        tileWidth,
        tileHeight,
        displayTextOnImage,
        tileFields = []
    }: {
        sample: ImageView;
        objectFit?: SampleImageObjectFit;
        tileWidth: number;
        tileHeight: number;
        displayTextOnImage?: string;
        /** Ids of the fields shown as chips on the tile. */
        tileFields?: string[];
    } = $props();

    const { gridViewThumbnailQualityStore, enforceColoringByClassStore } = useSettings();
    // With the flag on, the classification pills are one of the chip fields.
    const tileFieldsEnabled = useTileFieldsEnabled();
    const { imageSortBy } = useImageFilters();
    const { isSourceVisible, multipleSourcesVisible, collectionIdToName } =
        useAnnotationCollectionsFilter();
    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();
    // Missing metrics mean the image has no result for this evaluation, not a measured zero.
    const showMissingValue = $derived(
        $imageSortBy?.[0]?.source === 'evaluation_metric' &&
            sample.order_value == null &&
            sample.similarity_score == null
    );
    const chips = $derived(
        getImageTileChips({
            fields: tileFields,
            sample,
            isSourceVisible: $isSourceVisible,
            sourceNames: $collectionIdToName,
            multipleSourcesVisible: $multipleSourcesVisible,
            enforceColoringByClass: $enforceColoringByClassStore,
            customColors: $customLabelColorsStore,
            customSourceColors: $customSourceColorsStore
        })
    );
</script>

<SampleImage
    {sample}
    {objectFit}
    thumbnailQuality={$gridViewThumbnailQualityStore}
    thumbnailWidth={tileWidth}
    thumbnailHeight={tileHeight}
/>
{#if !$tileFieldsEnabled}
    <SampleClassificationPills
        {sample}
        hasBottomOverlay={Boolean(displayTextOnImage)}
        hasRightOverlay={showMissingValue ||
            hasValueBadge(sample.order_value, sample.similarity_score)}
    />
{/if}
<SampleAnnotations {sample} {objectFit} outputWidth={tileWidth} outputHeight={tileHeight} />
<TileFieldChips
    {chips}
    hasBottomOverlay={Boolean(displayTextOnImage)}
    hasRightOverlay={showMissingValue || hasValueBadge(sample.order_value, sample.similarity_score)}
/>

<SampleValueBadge
    {showMissingValue}
    orderValue={sample.order_value}
    similarityScore={sample.similarity_score}
    hasBottomOverlay={Boolean(displayTextOnImage)}
/>
{#if displayTextOnImage}
    <div
        class="pointer-events-none absolute inset-x-0 bottom-0 z-10 rounded-b-lg bg-black/60 px-2 py-1 text-xs font-medium text-white"
    >
        <span class="block truncate" title={displayTextOnImage}>
            {displayTextOnImage}
        </span>
    </div>
{/if}
