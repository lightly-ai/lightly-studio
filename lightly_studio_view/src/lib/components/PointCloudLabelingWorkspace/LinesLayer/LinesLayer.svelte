<script lang="ts">
    import { T } from '@threlte/core';
    import { BufferGeometry, Float32BufferAttribute } from 'three';
    import type { AnnotationClass } from '../domain';
    import type { SceneLines } from '../tickAnnotationsToLines';

    interface Props {
        lines: readonly SceneLines[];
        annotationClasses: readonly AnnotationClass[];
    }

    let { lines, annotationClasses }: Props = $props();

    const FALLBACK_COLOR = '#22d3ee';

    const items = $derived(
        lines.map((line) => {
            const geometry = new BufferGeometry();
            geometry.setAttribute('position', new Float32BufferAttribute(line.positions, 3));
            const color =
                annotationClasses.find(
                    (annotationClass) => annotationClass.id === line.annotationClassId
                )?.color ?? FALLBACK_COLOR;
            return { id: line.id, geometry, color };
        })
    );

    $effect(() => {
        const current = items;
        return () => current.forEach(({ geometry }) => geometry.dispose());
    });
</script>

<!-- Not pickable, so the lines never block a click on a cuboid. -->
{#each items as item (item.id)}
    <T.LineSegments geometry={item.geometry} raycast={() => null}>
        <T.LineBasicMaterial color={item.color} />
    </T.LineSegments>
{/each}
