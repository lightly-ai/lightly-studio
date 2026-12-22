<script lang="ts">
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import type { ImageSample } from '#lib/services/types.ts';
    import { cn, getGridImageURL, getGridThumbnailRequestSize } from '#lib/utils/index.ts';
    import { onMount } from 'svelte';
    import type { SampleImageObjectFit } from './types';
    import type { GridThumbnailQuality } from '#lib/utils/getGridThumbnailURL/getGridThumbnailURL.ts';

    const {
        sample,
        objectFit = 'contain',
        class: className,
        width,
        height,
        thumbnailQuality = 'raw',
        thumbnailWidth,
        thumbnailHeight
    }: {
        sample: Pick<ImageSample, 'sample_id' | 'file_path_abs' | 'sample'>;
        objectFit?: SampleImageObjectFit;
        class?: string;
        width?: number;
        height?: number;
        thumbnailQuality?: GridThumbnailQuality;
        thumbnailWidth?: number;
        thumbnailHeight?: number;
    } = $props();

    const { getCollectionVersion } = useGlobalStorage();

    // Store the collection version to use for cache busting
    let collectionVersion = $state('');

    onMount(async () => {
        if (sample?.sample?.collection_id) {
            collectionVersion = await getCollectionVersion(sample.sample.collection_id);
        }
    });

    const thumbnailUrl = $derived.by(() => {
        const devicePixelRatio = globalThis.window?.devicePixelRatio || 1;
        const renderedWidth = getGridThumbnailRequestSize(thumbnailWidth ?? 0, devicePixelRatio);
        const renderedHeight = getGridThumbnailRequestSize(thumbnailHeight ?? 0, devicePixelRatio);
        const hasRenderedSize = renderedWidth > 0 || renderedHeight > 0;
        return getGridImageURL({
            sampleId: sample.sample_id,
            quality: hasRenderedSize ? thumbnailQuality : 'raw',
            renderedWidth,
            renderedHeight,
            cacheBuster: collectionVersion
        });
    });
</script>

<img
    src={thumbnailUrl}
    alt={sample.file_path_abs}
    class={cn('sample-image rounded-lg bg-black', className)}
    style="--object-fit: {objectFit}"
    {width}
    {height}
    draggable="false"
    loading="lazy"
/>

<style>
    .sample-image {
        width: var(--sample-width, 100%);
        height: var(--sample-height, 100%);
        object-fit: var(--object-fit);
    }
</style>
