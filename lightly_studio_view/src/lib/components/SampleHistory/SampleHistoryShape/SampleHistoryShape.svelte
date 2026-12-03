<script lang="ts">
    import { polygonsToSvgPath } from '$lib/components/SampleAnnotation/utils';
    import type { HistoryShape } from '../sampleHistoryRows';

    const DASH_PATTERN = '6,4';

    const { shape, stroke, isDashed }: { shape: HistoryShape; stroke: string; isDashed: boolean } =
        $props();

    const dashArray = $derived(isDashed ? DASH_PATTERN : undefined);
</script>

{#if shape.kind === 'box'}
    <rect
        x={shape.x}
        y={shape.y}
        width={shape.width}
        height={shape.height}
        fill="none"
        {stroke}
        stroke-width="2"
        stroke-dasharray={dashArray}
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{:else}
    <path
        d={polygonsToSvgPath(shape.polygons)}
        fill="none"
        {stroke}
        stroke-width="2"
        stroke-dasharray={dashArray}
        vector-effect="non-scaling-stroke"
        pointer-events="none"
    />
{/if}
