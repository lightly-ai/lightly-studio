import { useThrelte } from '@threlte/core';
import { untrack } from 'svelte';
import { OrthographicCamera, type Box3 } from 'three';
import type { PointCloudPointsProps } from '../pointCloudPointsProps';
import {
    fitCameraToBounds,
    fitCameraToCuboid,
    followCuboidWithCamera
} from '../../pointCloudCamera';
import {
    applyCameraViewState,
    getCameraWorldUnitsPerPixel,
    type SceneViewState
} from '../../sceneViewState';

/** Owns camera fitting, resize handling, and bidirectional view synchronization. */
export function usePointCloudCamera(
    getOptions: () => Omit<
        PointCloudPointsProps,
        'batch' | 'colorMode' | 'pointSize' | 'intensityRange'
    >
) {
    const { renderer, invalidate } = useThrelte();
    const camera = $derived(getOptions().camera);
    const controls = $derived(getOptions().controls);
    const fitKey = $derived(getOptions().fitKey ?? '');
    const cameraMode = $derived(getOptions().cameraMode ?? 'perspective');
    const cameraCuboid = $derived(getOptions().cameraCuboid);
    // Refit only for a new selection. Each tick has its own annotation IDs, so the key uses the
    // track: on another tick of the same track, the views follow the cuboid instead.
    const cuboidFrameKey = $derived(
        cameraCuboid
            ? JSON.stringify([cameraCuboid.trackId ?? cameraCuboid.id, cameraCuboid.frameId])
            : undefined
    );
    const isScaleSource = $derived(getOptions().isScaleSource ?? false);
    const viewState = $derived(getOptions().viewState);
    const onViewStateChange = $derived(getOptions().onViewStateChange);
    let fittedKey: string | undefined;
    let fittedCuboidFrameKey: string | undefined;
    let followedCuboid: typeof cameraCuboid;
    let latestBounds: Box3 | undefined;
    let applyingViewState = false;
    const getViewportAspect = (): number => {
        const { clientWidth, clientHeight } = renderer.domElement;
        return clientHeight > 0 ? clientWidth / clientHeight : 1;
    };

    const hasDrawableViewport = (): boolean => {
        const { clientWidth, clientHeight } = renderer.domElement;
        return clientWidth > 0 && clientHeight > 0;
    };

    const fitCamera = () => {
        if (!latestBounds || !camera || !controls || !hasDrawableViewport()) return false;
        applyingViewState = true;
        try {
            if (
                cameraCuboid &&
                cameraMode !== 'perspective' &&
                camera instanceof OrthographicCamera
            ) {
                fitCameraToCuboid(camera, controls, cameraCuboid, cameraMode, getViewportAspect());
                followedCuboid = cameraCuboid;
            } else {
                fitCameraToBounds(camera, controls, latestBounds, cameraMode, getViewportAspect());
            }
            fittedKey = fitKey;
            fittedCuboidFrameKey = cuboidFrameKey;
        } finally {
            applyingViewState = false;
        }
        return true;
    };

    const refitCameraToViewport = () => {
        if (!latestBounds || !camera || !controls || !hasDrawableViewport()) return;
        const isFitOutdated = fittedKey !== fitKey || fittedCuboidFrameKey !== cuboidFrameKey;
        if (isFitOutdated && !fitCamera()) return;
        if (viewState) applyViewState(viewState);
        else keepCameraScale(camera, controls);
        invalidate();
    };

    // Without a shared view state, the camera keeps its own scale for the new viewport size.
    const keepCameraScale = (
        currentCamera: NonNullable<typeof camera>,
        currentControls: NonNullable<typeof controls>
    ) => {
        const { clientHeight } = renderer.domElement;
        const target = currentControls.target;
        const scale = getCameraWorldUnitsPerPixel(currentCamera, target, clientHeight);
        if (scale) applyViewState({ target: target.toArray(), worldUnitsPerPixel: scale });
        if (isScaleSource) publishViewState();
    };

    const publishViewState = () => {
        if (applyingViewState || !camera || !controls || fittedKey !== fitKey) return;
        const target = controls.target;
        if (!isScaleSource && !viewState) return;
        const worldUnitsPerPixel = getCameraWorldUnitsPerPixel(
            camera,
            target,
            renderer.domElement.clientHeight
        );
        if (worldUnitsPerPixel === undefined) return;
        onViewStateChange?.({
            target: [target.x, target.y, target.z],
            worldUnitsPerPixel
        });
    };

    const applyViewState = (currentViewState: SceneViewState | null | undefined) => {
        if (!currentViewState || !camera || !controls || fittedKey !== fitKey) return;
        const { clientWidth, clientHeight } = renderer.domElement;
        applyingViewState = true;
        try {
            if (
                applyCameraViewState(camera, controls.target, currentViewState, {
                    width: clientWidth,
                    height: clientHeight
                })
            )
                controls.update();
        } finally {
            applyingViewState = false;
        }
        invalidate();
    };

    $effect(() => {
        const currentCamera = camera;
        const currentControls = controls;
        if (!currentCamera || !currentControls) return;

        const handleControlChange = () => {
            if (applyingViewState) return;
            publishViewState();
        };
        currentControls.addEventListener('change', handleControlChange);
        return () => currentControls.removeEventListener('change', handleControlChange);
    });

    $effect(() => {
        if (!cuboidFrameKey || cameraMode === 'perspective' || !camera || !controls) return;
        void fitKey;
        untrack(() => {
            if (fitCamera()) invalidate();
        });
    });

    // The edited view stays put under the pointer. Sibling views follow the saved pose, and all
    // views follow the cuboid of the track to another tick.
    $effect(() => {
        const cuboid = cameraCuboid;
        if (!cuboid || cameraMode === 'perspective') return;
        untrack(() => {
            const previous = followedCuboid;
            if (!previous || cuboidFrameKey !== fittedCuboidFrameKey) return;
            followedCuboid = cuboid;
            const isEditedInThisView = previous.id === cuboid.id && getOptions().isActive?.();
            if (isEditedInThisView || !(camera instanceof OrthographicCamera) || !controls) return;
            followCuboidWithCamera(camera, controls, cameraMode, previous, cuboid);
            invalidate();
        });
    });

    $effect(() => {
        const currentViewState = viewState;
        applyViewState(currentViewState);
    });

    $effect(() => {
        const canvas = renderer.domElement;
        const resizeObserver = new ResizeObserver(refitCameraToViewport);
        resizeObserver.observe(canvas);
        return () => resizeObserver.disconnect();
    });

    return {
        updateBounds(bounds: Box3 | undefined) {
            latestBounds = bounds;
            if (fittedKey !== fitKey && bounds && camera && controls && fitCamera()) {
                if (viewState) applyViewState(viewState);
                else if (isScaleSource) publishViewState();
            }
        }
    };
}
