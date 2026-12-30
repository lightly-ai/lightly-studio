<script lang="ts">
    import { Object3D } from 'three';
    import type { ComponentProps } from 'svelte';
    import type CuboidGizmo from '../CuboidGizmo.svelte';
    import type { CuboidFaceResize } from '../CuboidFaceResize';

    /** Stands in for a 3D edit handle, which needs WebGL: one click moves or resizes the cuboid. */
    interface Props {
        mode?: ComponentProps<typeof CuboidGizmo>['mode'];
        annotation?: ComponentProps<typeof CuboidFaceResize>['annotation'];
        onTransformEnd?: (object: Object3D) => void;
        onResizeEnd?: ComponentProps<typeof CuboidFaceResize>['onResizeEnd'];
    }

    let { mode, annotation, onTransformEnd, onResizeEnd }: Props = $props();

    function edit() {
        onTransformEnd?.(new Object3D());
        if (!annotation) return;
        const { id, frameId, center, rotation } = annotation;
        onResizeEnd?.({ annotationId: id, frameId, center, rotation, size: [9, 9, 9] });
    }
</script>

<button onclick={edit}>{mode ?? 'resize'}</button>
