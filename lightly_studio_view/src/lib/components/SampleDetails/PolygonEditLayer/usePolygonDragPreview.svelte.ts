import { onDestroy } from 'svelte';
import { useAnnotationLabelContext } from '$lib/hooks';
import type { ImageBounds, PolygonParts } from '$lib/utils';
import type { PolygonDragCallbacks } from './createPolygonEditDrags';

interface UsePolygonDragPreviewParams {
    getAnnotationParts: () => PolygonParts;
    getBounds: () => ImageBounds;
    onCommit: PolygonDragCallbacks['onCommit'];
}

interface UsePolygonDragPreviewReturn {
    /** The drag preview while a drag runs, else the annotation's parts. */
    readonly parts: PolygonParts;
    dragCallbacks: PolygonDragCallbacks;
}

/** Call it during component init. */
export function usePolygonDragPreview({
    getAnnotationParts,
    getBounds,
    onCommit
}: UsePolygonDragPreviewParams): UsePolygonDragPreviewReturn {
    const { setIsMovingAnnotation } = useAnnotationLabelContext();
    let preview = $state<PolygonParts | null>(null);
    const parts = $derived(preview ?? getAnnotationParts());

    // The annotation card hides while a drag runs. Only the instance that started the drag resets it.
    let isDragging = false;
    const setDragging = (value: boolean) => {
        isDragging = value;
        setIsMovingAnnotation(value);
    };
    onDestroy(() => {
        if (isDragging) setIsMovingAnnotation(false);
    });

    const dragCallbacks: PolygonDragCallbacks = {
        getParts: () => parts,
        get bounds() {
            return getBounds();
        },
        onStart: () => setDragging(true),
        onPreview: (next) => (preview = next),
        onCommit,
        onEnd: () => {
            preview = null;
            setDragging(false);
        }
    };

    return {
        get parts() {
            return parts;
        },
        dragCallbacks
    };
}
