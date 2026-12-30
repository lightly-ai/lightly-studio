<script lang="ts">
    import type { CuboidBox } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';
    import { untrack } from 'svelte';
    import { useThrelte } from '@threlte/core';
    import { interactivity } from '@threlte/extras';
    import type * as Domain from '../domain';
    import type { createCuboidTransformState } from './cuboidTransformState';
    import { CuboidDraftTarget } from '../CuboidDraft';
    import {
        SprayBrushTarget,
        type SprayCuboid
    } from '#lib/components/PointCloudLabelingWorkspace/SprayCuboid/index.ts';
    import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
    import CuboidItem from './CuboidItem/CuboidItem.svelte';
    import { provideCuboidLayerContext } from './cuboidLayerContext';
    import { createCuboidHoverTracker } from './cuboidHoverTracker';
    import { createCuboidRenderItems, disposeCuboidRenderItems } from './cuboidRenderItems';
    import { addCuboidSelectionListeners } from './cuboidSelection';
    import type { SourceStylesById } from '../useSourceStyles';

    interface Props {
        cuboids: readonly Domain.CuboidAnnotation[];
        annotationClasses: readonly Domain.AnnotationClass[];
        /** Line style and opacity of the annotation sources, by source ID. */
        sourceStyles?: SourceStylesById;
        transforms: ReturnType<typeof createCuboidTransformState>;
        selectedAnnotationId?: string | null;
        hoveredAnnotationId?: string | null;
        activeTool?: Domain.WorkspaceTool;
        isEditingMode?: boolean;
        isCuboidLocked?: (cuboid: Domain.CuboidAnnotation) => boolean;
        cameraMode?: Domain.CameraMode;
        isActive?: () => boolean;
        groundPlaneBounds: Domain.Bounds3;
        pointBatch?: PointBatch;
        tick?: number;
        onselect?: (annotationId: string | null) => void;
        onhover?: (annotationId: string | null, handle: Domain.CuboidHandle | null) => void;
        onCreateCuboid?: (box: CuboidBox) => void;
        onCuboidDraftChange?: (box: CuboidBox | null) => void;
        spray?: SprayCuboid;
        onCuboidTransform?: (
            payload: Parameters<ReturnType<typeof createCuboidTransformState>['commit']>[0]
        ) => void;
    }

    interactivity();

    let {
        cuboids,
        annotationClasses,
        sourceStyles = {},
        transforms,
        selectedAnnotationId = null,
        hoveredAnnotationId = null,
        activeTool = 'select',
        isEditingMode = false,
        isCuboidLocked = () => false,
        cameraMode = 'perspective',
        isActive = () => false,
        groundPlaneBounds,
        pointBatch,
        tick,
        onselect,
        onhover,
        onCreateCuboid,
        onCuboidDraftChange,
        spray,
        onCuboidTransform
    }: Props = $props();

    const { renderer } = useThrelte();
    let renderCuboids = $state<ReturnType<typeof createCuboidRenderItems>>([]);
    const annotations = $derived(transforms.annotations);
    const cuboidIdsKey = $derived(
        JSON.stringify(
            cuboids
                .filter(({ id }) => cameraMode === 'perspective' || id === selectedAnnotationId)
                .map(({ id }) => id)
        )
    );
    const hoverTracker = createCuboidHoverTracker((id, handle) => onhover?.(id, handle));
    provideCuboidLayerContext(() => ({
        annotationClasses,
        sourceStyles,
        transforms,
        activeTool,
        isEditingMode,
        isCuboidLocked,
        cameraMode,
        isActive,
        hoverTracker,
        selectedAnnotationId,
        hoveredAnnotationId,
        onselect,
        onCuboidTransform
    }));

    $effect(() => {
        void cuboidIdsKey;
        hoverTracker.clear();
        untrack(() => onhover?.(null, null));
    });

    // Draws the live transform state, limited to the cuboids the viewport shows.
    const shownIds = $derived(new Set(cuboids.map(({ id }) => id)));

    $effect(() => {
        const shownAnnotations = $annotations.filter(({ id }) => shownIds.has(id));
        const visibleAnnotations =
            cameraMode === 'perspective'
                ? shownAnnotations
                : shownAnnotations.filter(({ id }) => id === selectedAnnotationId);
        const next = createCuboidRenderItems(visibleAnnotations, cameraMode);
        renderCuboids = next;
        return () => disposeCuboidRenderItems(next);
    });

    $effect(() => {
        return addCuboidSelectionListeners({
            canvas: renderer.domElement,
            activeTool,
            onselect,
            onhover: (id) => hoverTracker.handleSelectionHover(id),
            isCuboidClicked: () => hoverTracker.isClicked(),
            resetCuboidClicked: () => hoverTracker.resetClicked()
        });
    });
</script>

{#if activeTool === 'create-cuboid'}
    <CuboidDraftTarget
        bounds={groundPlaneBounds}
        {cameraMode}
        batch={pointBatch}
        {tick}
        onHighlightChange={(box) => onCuboidDraftChange?.(box)}
        onCreateCuboid={(p) => onCreateCuboid?.(p)}
    />
{/if}
{#if activeTool === 'spray-cuboid' && spray}
    <SprayBrushTarget {spray} />
{/if}

{#each renderCuboids as item (item.annotation.id)}
    <CuboidItem {item} />
{/each}
