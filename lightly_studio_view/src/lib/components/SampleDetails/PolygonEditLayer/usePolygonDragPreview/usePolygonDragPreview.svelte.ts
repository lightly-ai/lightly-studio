import { onDestroy } from 'svelte';
import { useAnnotationLabelContext } from '#lib/hooks/index.ts';
import type { ImageBounds, PolygonParts } from '#lib/utils/index.ts';
import type { PolygonDragCallbacks } from '../createPolygonEditDrags';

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
    // A mouse drag outlives the layer: d3-drag listens on the window until the mouse button is up.
    // A drag that the unmount interrupts does not save.
    let isDestroyed = false;
    onDestroy(() => {
        isDestroyed = true;
        if (isDragging) setIsMovingAnnotation(false);
    });

    const dragCallbacks: PolygonDragCallbacks = {
        getParts: () => parts,
        get bounds() {
            return getBounds();
        },
        onStart: () => setDragging(true),
        onPreview: (next) => {
            if (!isDestroyed) preview = next;
        },
        onCommit: (previous, next, edit) => {
            if (!isDestroyed) onCommit(previous, next, edit);
        },
        onEnd: () => {
            if (isDestroyed) return;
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
