<script lang="ts">
    import type {
        AnnotationView,
        VideoFrameAnnotationView
    } from '#lib/api/lightly_studio_local/index.ts';
    import SampleValueBadge from '#lib/components/SampleValueBadge/SampleValueBadge.svelte';
    import { useSettings } from '#lib/hooks/useSettings.ts';
    import { getGridFrameURL, getGridThumbnailRequestSize } from '#lib/utils/index.ts';
    import AnnotationItem from '../AnnotationItem/AnnotationItem.svelte';

    type Props = {
        annotation: AnnotationView;
        videoFrame: VideoFrameAnnotationView;
        containerWidth: number;
        containerHeight: number;
        showLabel: boolean;
        selected?: boolean;
    };

    let {
        annotation,
        containerWidth,
        containerHeight,
        videoFrame,
        showLabel = true,
        selected = false
    }: Props = $props();
    const { gridViewThumbnailQualityStore } = useSettings();

    const sample = $derived({
        width: videoFrame.width,
        height: videoFrame.height,
        url: getGridFrameURL({
            sampleId: videoFrame.sample_id,
            quality: $gridViewThumbnailQualityStore,
            renderedWidth: getGridThumbnailRequestSize(
                containerWidth,
                globalThis.window?.devicePixelRatio || 1
            ),
            renderedHeight: getGridThumbnailRequestSize(
                containerHeight,
                globalThis.window?.devicePixelRatio || 1
            )
        })
    });
</script>

<AnnotationItem {annotation} {containerHeight} {sample} {containerWidth} {showLabel} {selected} />
<!-- No `hasBottomOverlay`: the annotation class label sits on the bounding box, not the tile's bottom edge. -->
<SampleValueBadge orderValue={annotation.order_value} />
