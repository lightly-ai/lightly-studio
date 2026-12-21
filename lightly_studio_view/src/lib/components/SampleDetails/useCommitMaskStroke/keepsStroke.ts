import type { PixelMask } from '#lib/services/maskEditStore/index.ts';

/** The selection that a mask tool checks while a stroke is active. */
export interface SelectionState {
    annotationId: string | null;
    lastCreatedAnnotationId: string | null | undefined;
}

/**
 * Tells if a stroke on `targetId` (null creates an annotation) lasts after a selection change.
 * A create that selects its annotation mid-stroke keeps a stroke without a target. A stroke on the
 * selected annotation lasts while the store has its mask: the annotations may lack a created
 * annotation until the next reload.
 */
export function keepsStroke(
    targetId: string | null,
    { annotationId, lastCreatedAnnotationId }: SelectionState,
    currentMask: (annotationId: string) => PixelMask | null
): boolean {
    if (targetId === null) {
        return annotationId === null || annotationId === lastCreatedAnnotationId;
    }
    return annotationId === targetId && currentMask(annotationId) !== null;
}
