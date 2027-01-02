<script lang="ts">
    import type { ModelAnnotationPreview } from '#lib/api/lightly_studio_local/index.ts';
    import SampleAnnotationSegmentationRLE from '#lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/SampleAnnotationSegmentationRLE.svelte';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { getPreviewMaskOpacity } from '../previewMaskOpacity';

    interface Props {
        // A null mask shows only the box, e.g. for an object detection model.
        preview: Pick<ModelAnnotationPreview, 'bbox' | 'segmentation_mask'>;
        image: { width: number };
        saveAs: 'mask' | 'box';
    }

    let { preview, image, saveAs }: Props = $props();

    const { maskOpacity } = useGlobalStorage();
</script>

<g pointer-events="none" data-testid="annotation-preview">
    {#if saveAs === 'mask' && preview.segmentation_mask !== null}
        <SampleAnnotationSegmentationRLE
            width={image.width}
            segmentation={preview.segmentation_mask}
            colorFill="rgba(34, 197, 94, 0.55)"
            opacity={getPreviewMaskOpacity({ maskOpacity: $maskOpacity })}
        />
    {/if}
    <rect
        x={preview.bbox.x}
        y={preview.bbox.y}
        width={preview.bbox.width}
        height={preview.bbox.height}
        fill="none"
        stroke="#86efac"
        stroke-width="2"
        stroke-linejoin="round"
        stroke-dasharray="6 5"
        vector-effect="non-scaling-stroke"
    />
</g>
