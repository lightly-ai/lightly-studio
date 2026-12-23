<script module lang="ts">
    import { defineMeta } from '@storybook/addon-svelte-csf';
    import type { ComponentProps } from 'svelte';
    import { Canvas, T } from '@threlte/core';
    import { OrbitControls } from '@threlte/extras';
    import * as THREE from 'three';
    import { createAnnotationFixture } from '#lib/components/PointCloudLabelingWorkspace/domain/domain.testHelpers.ts';
    import { createCuboidAnnotation } from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';
    import CuboidLayer from './CuboidLayer.svelte';
    import { createCuboidTransformState } from './cuboidTransformState';

    const classes = [
        { id: 'vehicle', name: 'Vehicle', color: '#3b82f6' },
        { id: 'gallery-0', name: 'Gallery 0', color: '#22d3ee' },
        { id: 'gallery-1', name: 'Gallery 1', color: '#a78bfa' },
        { id: 'gallery-2', name: 'Gallery 2', color: '#facc15' },
        { id: 'gallery-3', name: 'Gallery 3', color: '#fb7185' },
        { id: 'gallery-4', name: 'Gallery 4', color: '#4ade80' }
    ];
    const bounds = { min: [-10, -10, -10], max: [10, 10, 10] } as const;
    const vehicle = createAnnotationFixture();
    const placements = [
        { center: [-8, 0, 1], yawDegrees: 0, annotationClassId: 'gallery-0' },
        { center: [-4, 0, 1], yawDegrees: 45, annotationClassId: 'gallery-1' },
        { center: [0, 0, 1], yawDegrees: 90, annotationClassId: 'gallery-2' },
        { center: [4, 0, 1], yawDegrees: 135, annotationClassId: 'gallery-3' },
        { center: [8, 0, 1], yawDegrees: -45, annotationClassId: 'gallery-4' }
    ] as const;
    const multipleCuboids = placements.map(({ center, yawDegrees, annotationClassId }, index) => {
        const halfYaw = (yawDegrees * Math.PI) / 360;
        return createCuboidAnnotation({
            ...vehicle,
            id: `annotation-${index}`,
            annotationClassId,
            center,
            size: vehicle.size,
            rotation: [0, 0, Math.sin(halfYaw), Math.cos(halfYaw)],
            trackId: null,
            trackNumber: null,
            keyframeId: null
        });
    });

    const SOURCE_IDS = ['ground-truth', 'dashed-source', 'faded-source'] as const;
    const cuboidsFromSources = multipleCuboids.slice(1, 4).map((cuboid, index) => ({
        ...cuboid,
        annotationSourceId: SOURCE_IDS[index]
    }));
    const sourceStyles = {
        'dashed-source': { lineStyle: 'dashed', opacity: 1 },
        'faded-source': { lineStyle: 'solid', opacity: 0.3 }
    } as const;

    function createStoryTransforms(cuboids: ComponentProps<typeof CuboidLayer>['cuboids']) {
        const transforms = createCuboidTransformState({ onTransform: async () => true });
        transforms.reconcile(cuboids);
        return transforms;
    }

    const { Story } = defineMeta({
        title: 'Components/PointCloudLabelingWorkspace/CuboidLayer',
        component: CuboidLayer,
        tags: ['autodocs'],
        parameters: { layout: 'fullscreen' },
        args: {
            annotationClasses: classes,
            groundPlaneBounds: bounds,
            selectedAnnotationId: null,
            hoveredAnnotationId: null,
            activeTool: 'select' as const
        }
    });
</script>

<script lang="ts">
    let hoveredAnnotationId = $state<string | null>(null);
</script>

{#snippet scene(args)}
    {@const transforms = createStoryTransforms(args.cuboids ?? [])}
    <div class="relative h-screen w-screen bg-black">
        <Canvas>
            <T.Color attach="background" args={['#10141c']} />
            <T.PerspectiveCamera position={[18, -22, 16]} makeDefault fov={50} up={[0, 0, 1]}>
                <OrbitControls
                    target={[0, 0, 0]}
                    enableDamping
                    screenSpacePanning={false}
                    mouseButtons={{
                        LEFT: THREE.MOUSE.PAN,
                        MIDDLE: THREE.MOUSE.DOLLY,
                        RIGHT: THREE.MOUSE.ROTATE
                    }}
                    touches={{ ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE }}
                />
            </T.PerspectiveCamera>
            <T.AmbientLight intensity={1.5} />
            <T.GridHelper args={[24, 24, '#344054', '#202938']} rotation={[Math.PI / 2, 0, 0]} />
            <CuboidLayer
                {...args}
                {transforms}
                {hoveredAnnotationId}
                onhover={(id) => {
                    hoveredAnnotationId = id;
                }}
            />
        </Canvas>
    </div>
{/snippet}

<Story
    name="Cuboid gallery"
    args={{ cuboids: multipleCuboids }}
    parameters={{
        docs: {
            description: {
                story: 'Five cuboids at varying yaw angles rendered as class-colored wireframes with heading arrows.'
            }
        }
    }}
    template={scene}
/>

<Story
    name="Selected cuboid"
    args={{ cuboids: multipleCuboids, selectedAnnotationId: 'annotation-2' }}
    parameters={{
        docs: {
            description: {
                story: 'The center cuboid is selected. A visual transform gizmo appears at its center and edges are brighter.'
            }
        }
    }}
    template={scene}
/>

<Story
    name="Source styles"
    args={{ cuboids: cuboidsFromSources, sourceStyles }}
    parameters={{
        docs: {
            description: {
                story: 'Three cuboids from different annotation sources: the default style, a dashed style, and a reduced opacity. Hover over a cuboid to see its faded fill.'
            }
        }
    }}
    template={scene}
/>

<Story
    name="Hovered cuboid"
    args={{ cuboids: [multipleCuboids[2]] }}
    parameters={{
        docs: {
            description: {
                story: 'Hover over the cuboid to see its hover highlight.'
            }
        }
    }}
    template={scene}
/>

<Story
    name="Orthographic rotation"
    args={{
        cuboids: multipleCuboids,
        selectedAnnotationId: 'annotation-2',
        activeTool: 'select',
        cameraMode: 'top'
    }}
>
    {#snippet template(args)}
        {@const transforms = createStoryTransforms(args.cuboids ?? [])}
        <div class="h-screen w-screen bg-black">
            <Canvas>
                <T.Color attach="background" args={['#10141c']} />
                <T.OrthographicCamera makeDefault position={[0, 0, 20]} zoom={60} up={[0, 1, 0]}>
                    <OrbitControls target={[0, 0, 1]} enableRotate={false} />
                </T.OrthographicCamera>
                <T.GridHelper
                    args={[24, 24, '#344054', '#202938']}
                    rotation={[Math.PI / 2, 0, 0]}
                />
                <CuboidLayer {...args} {transforms} />
            </Canvas>
        </div>
    {/snippet}
</Story>
