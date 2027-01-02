<script lang="ts">
    import { untrack } from 'svelte';
    import type {
        AnnotationView,
        ImageAnnotationView
    } from '#lib/api/lightly_studio_local/index.ts';
    import SampleValueBadge from '#lib/components/SampleValueBadge/SampleValueBadge.svelte';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { useSettings } from '#lib/hooks/useSettings.ts';
    import { getGridImageURL, getGridThumbnailRequestSize } from '#lib/utils/index.ts';
    import AnnotationItem from '../AnnotationItem/AnnotationItem.svelte';
    import type { CropWindow } from '../AnnotationItem/renderCropObjectUrl';

    type Props = {
        annotation: AnnotationView;
        image: ImageAnnotationView;
        containerWidth: number;
        containerHeight: number;
        cachedCollectionVersion: string;
        showLabel: boolean;
        selected?: boolean;
        onCropWindowChange?: (annotationId: string, window: CropWindow | null) => void;
    };

    let {
        annotation,
        containerWidth,
        containerHeight,
        image,
        cachedCollectionVersion = '',
        showLabel = true,
        selected = false,
        onCropWindowChange
    }: Props = $props();

    const { getCollectionVersion } = useGlobalStorage();
    const { gridViewThumbnailQualityStore } = useSettings();

    // Store collection version for cache busting
    let collectionVersion = $state(untrack(() => cachedCollectionVersion));
    let collectionVersionLoaded = $state(untrack(() => !!cachedCollectionVersion));

    // Component is loaded when both collection version and image are loaded
    const isLoaded = $derived(collectionVersionLoaded);

    $effect(() => {
        if (!cachedCollectionVersion && image?.sample?.collection_id && !collectionVersionLoaded) {
            (async () => {
                const version = await getCollectionVersion(image.sample.collection_id);
                collectionVersion = version;
                collectionVersionLoaded = true;
            })();
        }

        if (cachedCollectionVersion && !collectionVersionLoaded) {
            collectionVersionLoaded = true;
        }
    });

    // Force CSS background to reload by using an incrementally different URL
    // This is a more aggressive approach to force the browser to reload the image
    const uniqueImageUrl = $derived(
        image
            ? getGridImageURL({
                  sampleId: image.sample_id,
                  quality: $gridViewThumbnailQualityStore,
                  renderedWidth: getGridThumbnailRequestSize(
                      containerWidth,
                      globalThis.window?.devicePixelRatio || 1
                  ),
                  renderedHeight: getGridThumbnailRequestSize(
                      containerHeight,
                      globalThis.window?.devicePixelRatio || 1
                  ),
                  cacheBuster: collectionVersion
              })
            : ''
    );

    const sample = $derived({
        width: image.width,
        height: image.height,
        url: uniqueImageUrl
    });
</script>

{#if isLoaded}
    <AnnotationItem
        {annotation}
        {containerHeight}
        {sample}
        {containerWidth}
        {showLabel}
        {selected}
        {onCropWindowChange}
    />
    <!-- No `hasBottomOverlay`: the annotation class label sits on the bounding box, not the tile's bottom edge. -->
    <SampleValueBadge orderValue={annotation.order_value} />
{/if}
