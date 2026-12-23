<script lang="ts">
    import { polygonPartToSvgPath } from '../utils';

    interface Props {
        polygons: Array<Array<[number, number]>>;
        label: string;
        colorStroke: string;
        colorFill: string;
        opacity: number;
    }

    const { polygons, label, colorStroke, colorFill, opacity }: Props = $props();
</script>

<g
    fill-rule="evenodd"
    stroke={colorStroke}
    stroke-width="2"
    fill={colorFill}
    fill-opacity={opacity}
    aria-label={label}
    data-testid="annotation_polygon"
>
    {#each polygons as part, partIndex (partIndex)}
        <path
            d={polygonPartToSvgPath(part)}
            vector-effect="non-scaling-stroke"
            pointer-events="all"
            data-testid="annotation_polygon_part"
        />
    {/each}
</g>
