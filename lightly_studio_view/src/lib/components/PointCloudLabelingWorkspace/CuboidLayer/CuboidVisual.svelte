<script lang="ts">
    import { T } from '@threlte/core';
    import { Color, DoubleSide, Vector3 } from 'three';
    import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js';
    import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js';
    import CuboidHeadingIndicator from './CuboidHeadingIndicator/CuboidHeadingIndicator.svelte';
    import { createCuboidRenderItems } from './cuboidRenderItems';
    import type { SourceLineStyle } from '../useSourceStyles';

    // Dash and gap lengths of a dashed edge, in meters.
    const DASH_SIZE_M = 0.3;
    const GAP_SIZE_M = 0.2;
    const FILL_OPACITY = 0.25;

    /** Inputs and callbacks for cuboid visual. */
    interface Props {
        /** Render resources and annotation metadata for this cuboid. */
        item: ReturnType<typeof createCuboidRenderItems>[number];
        /** Local origin of the heading arrow. */
        headingOrigin: Vector3;
        /** Unmodified class color for the heading indicator and fill. */
        baseColor: string;
        /** Interaction-aware edge color. */
        edgeColor: Color;
        /** Edge line style of the cuboid's annotation source. */
        lineStyle?: SourceLineStyle;
        /** Opacity of the whole cuboid (edges, fill and heading arrow), from 0 to 1. */
        opacity?: number;
        /** Whether this cuboid is currently hovered. */
        isHovered?: boolean;
        /** Whether this cuboid is currently selected. */
        isSelected?: boolean;
        /**
         * Fires when the pointer clicks this cuboid. All overlapping cuboids fire without
         * stopping propagation so the layer can pick the smallest-volume winner.
         */
        onhit?: (annotationId: string, volume: number) => void;
        /**
         * Fires when the pointer enters this cuboid. All overlapping cuboids fire without
         * stopping propagation so the layer can track the smallest-volume winner.
         */
        onhoverenter?: (annotationId: string, volume: number) => void;
        /** Fires when the pointer leaves this cuboid. */
        onhoverleave?: (annotationId: string) => void;
    }

    let {
        item,
        headingOrigin,
        baseColor,
        edgeColor,
        lineStyle = 'solid',
        opacity = 1,
        isHovered = false,
        isSelected = false,
        onhit,
        onhoverenter,
        onhoverleave
    }: Props = $props();

    const volume = $derived(
        item.annotation.size[0] * item.annotation.size[1] * item.annotation.size[2]
    );
    // Orthographic views fill only the flattened rectangle, so the depth extent collapses.
    const fillSize = $derived.by(() => {
        const size: [number, number, number] = [...item.annotation.size];
        if (item.depthAxis !== null) size[item.depthAxis] = 0.001;
        return size;
    });
    const showFill = $derived(isHovered || isSelected);

    let edges: LineSegments2 | undefined = $state();
    // Dashes need the length along each segment, which depends on the geometry.
    $effect(() => {
        void item.geometry;
        edges?.computeLineDistances();
    });

    function onClick(): void {
        onhit?.(item.annotation.id, volume);
        // No stopPropagation — all overlapping cuboids fire so the layer picks the smallest.
    }
</script>

<T.Group>
    <T is={LineSegments2} geometry={item.geometry} bind:ref={edges}>
        <!-- Keep the annotation outline visible through dense point-cloud regions. -->
        <T
            is={LineMaterial}
            color={edgeColor}
            linewidth={2}
            depthTest={false}
            dashed={lineStyle === 'dashed'}
            dashSize={DASH_SIZE_M}
            gapSize={GAP_SIZE_M}
            transparent={opacity < 1}
            {opacity}
        />
    </T>
    {#if showFill}
        <T.Mesh>
            <T.BoxGeometry args={fillSize} />
            <T.MeshBasicMaterial
                color={baseColor}
                opacity={FILL_OPACITY * opacity}
                transparent={true}
                depthWrite={false}
                side={DoubleSide}
            />
        </T.Mesh>
    {/if}
</T.Group>
<CuboidHeadingIndicator origin={headingOrigin} color={baseColor} {opacity} />
<T.Mesh
    visible={false}
    onclick={onClick}
    onpointerenter={() => onhoverenter?.(item.annotation.id, volume)}
    onpointerleave={() => onhoverleave?.(item.annotation.id)}
>
    <T.BoxGeometry args={[...item.annotation.size]} />
    <T.MeshBasicMaterial />
</T.Mesh>
