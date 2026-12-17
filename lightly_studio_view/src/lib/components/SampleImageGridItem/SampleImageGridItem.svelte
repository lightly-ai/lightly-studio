<script lang="ts">
    import type { ImageView } from '$lib/api/lightly_studio_local';
    import SampleValueBadge from '$lib/components/SampleValueBadge/SampleValueBadge.svelte';
    import WorkflowStateBadge from '$lib/components/Workflow/WorkflowStateBadge/WorkflowStateBadge.svelte';
    import { hasValueBadge } from '$lib/components/SampleValueBadge/SampleValueBadge.helpers';
    import { getImageTileChips, TileFieldChips } from '$lib/components/TileFieldChips';
    import { useAnnotationCollectionsFilter, useCustomSourceColors } from '$lib/hooks';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import { useImageFilters } from '$lib/hooks/useImageFilters/useImageFilters';
    import { useSettings } from '$lib/hooks/useSettings';
    import type { TileFieldId } from '$lib/utils';
    import { SampleAnnotations, SampleImage } from '..';
    import type { SampleImageObjectFit } from '../SampleImage/types';

    const {
        sample,
        objectFit,
        tileWidth,
        tileHeight,
        displayTextOnImage,
        tileFields
    }: {
        sample: ImageView;
        objectFit?: SampleImageObjectFit;
        tileWidth: number;
        tileHeight: number;
        displayTextOnImage?: string;
        /** Ids of the fields shown as chips. */
        tileFields: TileFieldId[];
    } = $props();

    const { gridViewThumbnailQualityStore } = useSettings();
    const { imageSortBy } = useImageFilters();
    const { isSourceVisible, collectionIdToName } = useAnnotationCollectionsFilter();
    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();
    // Missing metrics mean the image has no result for this evaluation, not a measured zero.
    const showMissingValue = $derived(
        $imageSortBy?.[0]?.source === 'evaluation_metric' &&
            sample.order_value == null &&
            sample.similarity_score == null
    );
    const hasBottomOverlay = $derived(Boolean(displayTextOnImage));
    const hasRightOverlay = $derived(
        showMissingValue || hasValueBadge(sample.order_value, sample.similarity_score)
    );
    const chips = $derived(
        getImageTileChips({
            fields: tileFields,
            sample,
            isSourceVisible: $isSourceVisible,
            collectionIdToName: $collectionIdToName,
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
<TileFieldChips {chips} {tileWidth} {hasBottomOverlay} {hasRightOverlay} />
<SampleAnnotations {sample} {objectFit} outputWidth={tileWidth} outputHeight={tileHeight} />
{#if sample.workflow}
    <!-- Below 128px the label would truncate to one letter next to the selection box. -->
    <WorkflowStateBadge state={sample.workflow.state} compact={tileWidth < 128} />
{/if}

<SampleValueBadge
    {showMissingValue}
    orderValue={sample.order_value}
    similarityScore={sample.similarity_score}
    {hasBottomOverlay}
/>
{#if displayTextOnImage}
    <!-- Keeps the filename and the chips readable on bright images. It covers the annotations,
         which are on z-[1], and stays under the filename and the chips. Small tiles keep most of
         the image clear. -->
    <div
        class="pointer-events-none absolute inset-x-0 bottom-0 z-[2] h-20 max-h-[60%] rounded-b-lg bg-gradient-to-t from-black/80 to-transparent"
        data-testid="filename-scrim"
    ></div>
    <div
        class="pointer-events-none absolute inset-x-0 bottom-0 z-10 rounded-b-lg bg-black/60 px-2 py-1 text-xs font-medium text-white"
    >
        <span class="block truncate" title={displayTextOnImage}>
            {displayTextOnImage}
        </span>
    </div>
{/if}
