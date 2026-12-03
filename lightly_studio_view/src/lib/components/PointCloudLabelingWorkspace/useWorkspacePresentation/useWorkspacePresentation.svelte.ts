import { fromStore } from 'svelte/store';
import type { ColorMode } from '$lib/components/PointCloudViewer';
import { useGlobalStorage } from '$lib/hooks';
import { useSessionStorage } from '$lib/hooks/useSessionStorage/useSessionStorage';
import type { PanelDock } from '../PanelDockToggle';

/** Owns scene display preferences and editing availability. */
export function useWorkspacePresentation() {
    const { isEditingMode } = useGlobalStorage();
    const showOrthographicViews = useSessionStorage<boolean>(
        'lightlyStudio_pointCloudOrthographicViewsEnabled',
        true
    );
    let selectedColorMode = $state<Exclude<ColorMode, 'none'> | null>(null);
    const pointSize = useSessionStorage<number>('lightlyStudio_pointCloudPointSize', 2);
    const showNavigationHelpers = useSessionStorage<boolean>(
        'lightlyStudio_pointCloudShowNavigationHelpers',
        true
    );
    const orthographicDockStore = useSessionStorage<PanelDock>(
        'lightlyStudio_pointCloudOrthographicViewsDock',
        'bottom'
    );
    const cameraStripDockStore = useSessionStorage<PanelDock>(
        'lightlyStudio_pointCloudCameraStripDock',
        'bottom'
    );
    const trackQualityDockStore = useSessionStorage<PanelDock>(
        'lightlyStudio_pointCloudTrackQualityDock',
        'bottom'
    );
    const egoMotionDockStore = useSessionStorage<PanelDock>(
        'lightlyStudio_pointCloudEgoMotionDock',
        'bottom'
    );
    const orthographic = fromStore(showOrthographicViews);
    const orthographicDock = fromStore(orthographicDockStore);
    const cameraStripDock = fromStore(cameraStripDockStore);
    const trackQualityDock = fromStore(trackQualityDockStore);
    const egoMotionDock = fromStore(egoMotionDockStore);
    const editing = fromStore(isEditingMode);
    const points = fromStore(pointSize);
    const helpers = fromStore(showNavigationHelpers);

    return {
        get isEditingMode() {
            return editing.current;
        },
        get showOrthographicViews() {
            return orthographic.current;
        },
        get orthographicDock() {
            return orthographicDock.current;
        },
        get cameraStripDock() {
            return cameraStripDock.current;
        },
        get trackQualityDock() {
            return trackQualityDock.current;
        },
        get egoMotionDock() {
            return egoMotionDock.current;
        },
        get pointSize() {
            return points.current;
        },
        get showNavigationHelpers() {
            return helpers.current;
        },
        get colorMode() {
            return selectedColorMode ?? ('intensity' as const);
        },
        setColorMode: (mode: Exclude<ColorMode, 'none'>) => {
            selectedColorMode = mode;
        },
        setPointSize: pointSize.set,
        setShowNavigationHelpers: showNavigationHelpers.set,
        toggleOrthographicProjections: showOrthographicViews.set,
        setOrthographicDock: orthographicDockStore.set,
        setCameraStripDock: cameraStripDockStore.set,
        setTrackQualityDock: trackQualityDockStore.set,
        setEgoMotionDock: egoMotionDockStore.set
    };
}
