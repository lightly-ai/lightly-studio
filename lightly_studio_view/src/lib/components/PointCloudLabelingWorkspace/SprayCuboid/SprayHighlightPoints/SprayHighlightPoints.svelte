<script lang="ts">
    import { T } from '@threlte/core';
    import { onDestroy } from 'svelte';
    import { BufferAttribute, BufferGeometry, PointsMaterial } from 'three';
    import type { SpraySelection } from '../spraySelection.svelte';

    /** Highlights the sprayed points on top of the point cloud. */
    interface Props {
        selection: SpraySelection;
    }

    let { selection }: Props = $props();

    const HIGHLIGHT_RENDER_ORDER = 998;
    const material = new PointsMaterial({
        color: '#facc15',
        size: 4,
        sizeAttenuation: false,
        depthTest: false
    });

    const geometry = $derived.by(() => {
        void selection.version;
        const positions = new BufferAttribute(selection.getSelectedPositions(), 3);
        return new BufferGeometry().setAttribute('position', positions);
    });

    $effect(() => {
        const current = geometry;
        return () => current.dispose();
    });

    onDestroy(() => material.dispose());
</script>

<T.Points {geometry} {material} renderOrder={HIGHLIGHT_RENDER_ORDER} />
