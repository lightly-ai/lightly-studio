<script lang="ts">
    import type { CuboidBox } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
    import { cn } from '#lib/utils/index.ts';
    import { resolveSceneViewportProps } from './resolveSceneViewportProps';
    import type { Snippet } from 'svelte';
    import type {
        ColorMode,
        PointBatch,
        SceneViewState
    } from '#lib/components/PointCloudViewer/index.ts';
    import type {
        AnnotationClass,
        AnnotationSource,
        Bounds3,
        CuboidAnnotation,
        CuboidHandle,
        CameraMode,
        WorkspaceTool
    } from '../domain';
    import type { SourceStylesById } from '../useSourceStyles';
    import type { createCuboidTransformState } from '../CuboidLayer/cuboidTransformState';
    import {
        SprayBrushCursor,
        type SprayCuboid
    } from '#lib/components/PointCloudLabelingWorkspace/SprayCuboid/index.ts';
    interface Props {
        header?: Snippet;
        tools?: Snippet;
        batch?: PointBatch;
        tick?: number;
        colorMode?: ColorMode;
        pointSize?: number;
        intensityRange?: [number, number];
        cuboids?: readonly CuboidAnnotation[];
        annotationClasses?: readonly AnnotationClass[];
        annotationSources?: readonly AnnotationSource[];
        sourceStyles?: SourceStylesById;
        transforms: ReturnType<typeof createCuboidTransformState>;
        pointCloudBounds?: Bounds3;
        fitKey?: string;
        selectedAnnotationId?: string | null;
        hoveredAnnotationId?: string | null;
        activeTool?: WorkspaceTool;
        isEditingMode?: boolean;
        isCuboidLocked?: (cuboid: CuboidAnnotation) => boolean;
        cameraMode?: CameraMode;
        isScaleSource?: boolean;
        showNavigationHelpers?: boolean;
        showActiveBorder?: boolean;
        onselect?: (annotationId: string | null) => void;
        onhover?: (annotationId: string | null, handle: CuboidHandle | null) => void;
        onCreateCuboid?: (box: CuboidBox) => void;
        draftCuboid?: CuboidBox | null;
        onCuboidDraftChange?: (box: CuboidBox | null) => void;
        spray?: SprayCuboid;
        onCuboidTransform?: Parameters<typeof resolveSceneViewportProps>[0]['onCuboidTransform'];
        onPreviousTick?: () => void;
        onNextTick?: () => void;
        egoRange?: Parameters<typeof resolveSceneViewportProps>[0]['egoRange'];
        viewState?: SceneViewState | null;
        onViewStateChange?: (viewState: SceneViewState) => void;
    }
    import { useSceneViewport } from './useSceneViewport/useSceneViewport.svelte';
    import { provideSceneViewportContext } from './sceneViewportContext';
    import SceneViewportCanvas from './SceneViewportCanvas/SceneViewportCanvas.svelte';
    import SceneViewportOverlay from './SceneViewportOverlay/SceneViewportOverlay.svelte';
    let { pointSize = $bindable(2), ...inputs }: Props = $props();
    const viewportProps = $derived(resolveSceneViewportProps({ ...inputs, pointSize }));
    const interaction = useSceneViewport(() => viewportProps);
    provideSceneViewportContext({ getProps: () => viewportProps, interaction });
</script>

<!-- Viewports receive focus for keyboard navigation. -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div
    class={cn(
        'relative h-full w-full',
        (viewportProps.activeTool === 'create-cuboid' ||
            viewportProps.activeTool === 'spray-cuboid') &&
            'cursor-crosshair'
    )}
    role="application"
    aria-label="Point-cloud scene viewport"
    aria-current={interaction.isActive ? 'true' : undefined}
    data-testid="workspace-scene-viewport"
    tabindex="0"
    onpointerenter={interaction.activate}
    onpointerdown={interaction.activate}
    onfocusin={interaction.activate}
    onmousemove={interaction.handleMouseMove}
    bind:this={interaction.viewport}
>
    <SceneViewportCanvas />
    <SceneViewportOverlay />
    <!-- The canvas fills this element, so the cursor and the brush share one origin. -->
    {#if viewportProps.activeTool === 'spray-cuboid' && viewportProps.spray}
        <SprayBrushCursor
            radius={viewportProps.spray.brushRadius}
            isErasing={viewportProps.spray.isErasing}
        />
    {/if}
</div>
