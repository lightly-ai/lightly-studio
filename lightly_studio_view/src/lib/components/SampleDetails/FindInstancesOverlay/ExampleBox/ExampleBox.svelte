<script lang="ts">
    import NormalizedBoxRect from '$lib/components/SampleDetails/NormalizedBoxRect/NormalizedBoxRect.svelte';
    import type { boxFromPoints } from '$lib/components/SampleDetails/useDragBox/useDragBox.helpers';

    const TAG_SIZE = 18;
    const FONT_SIZE = 11;

    interface Props {
        box: ReturnType<typeof boxFromPoints>;
        image: { width: number; height: number };
        // The number of the example in the pop-up, e.g. 2 for "Example 2".
        number: number;
        // Screen pixels per image pixel, so the tag keeps its size when zooming.
        scale: number;
    }

    let { box, image, number, scale }: Props = $props();

    // Keeps the tag inside the image at its top and right edges.
    const tagSizeInImage = $derived(TAG_SIZE / scale);
    const x = $derived(Math.min(box.x * image.width, image.width - tagSizeInImage));
    const y = $derived(Math.max(0, box.y * image.height - tagSizeInImage));
</script>

<NormalizedBoxRect {box} {image} dashed />
<!-- Plain SVG, as WebKit misplaces styled HTML in a scaled foreignObject. -->
<g
    transform={`translate(${x} ${y}) scale(${1 / scale})`}
    pointer-events="none"
    data-testid="example-box-tag"
>
    <rect width={TAG_SIZE} height={TAG_SIZE} rx="4" fill="#3b82f6" />
    <text
        x={TAG_SIZE / 2}
        y={TAG_SIZE / 2}
        dominant-baseline="central"
        text-anchor="middle"
        font-size={FONT_SIZE}
        font-weight="600"
        fill="white"
    >
        {number}
    </text>
</g>
