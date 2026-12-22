import {
    computeBoundingBoxFromMask,
    encodeBinaryMaskToRLE
} from '#lib/components/SampleAnnotation/utils.ts';
import type { EditableAnnotation } from './createCachedMasks';
import { orderMaskChanges } from './orderMaskChanges';
import type { AnnotationOrigin, PixelMask, StrokeEdit } from './types';

/** The annotation that a stroke paints. `newOrigin` is set when the stroke creates it. */
export interface StrokeTarget {
    id: string;
    newOrigin: Extract<AnnotationOrigin, { kind: 'new' }> | null;
}

interface ToOrderedEditsParams {
    size: { width: number; height: number };
    /** The mask after the stroke of each annotation that it changed; null when deleted. */
    after: Map<string, PixelMask | null>;
    /** The annotations before the stroke. */
    editable: Map<string, EditableAnnotation>;
    target: StrokeTarget;
}

/** The edit of each annotation that a stroke changed, in the safe order. */
export function toOrderedEdits({
    size,
    after,
    editable,
    target
}: ToOrderedEditsParams): [string, StrokeEdit][] {
    const changes = [...after].map(([id, mask]) => ({
        id,
        before: editable.get(id)?.mask ?? null,
        after: mask
    }));
    return orderMaskChanges(changes).map((change) => [
        change.id,
        toEdit(size, change.after, originOf(editable, target, change.id))
    ]);
}

function toEdit(
    size: { width: number; height: number },
    mask: PixelMask | null,
    origin: AnnotationOrigin
): StrokeEdit {
    if (mask === null) return { kind: 'deleted', origin };
    const encoded = {
        rle: encodeBinaryMaskToRLE(mask),
        boundingBox: computeBoundingBoxFromMask(mask, size.width, size.height)
    };
    return { kind: 'mask', pixels: mask, encoded, origin };
}

function originOf(
    editable: Map<string, EditableAnnotation>,
    target: StrokeTarget,
    annotationId: string
): AnnotationOrigin {
    if (annotationId === target.id && target.newOrigin !== null) return target.newOrigin;
    const annotation = editable.get(annotationId);
    // applyStroke changes only annotations that it got a mask for.
    if (annotation === undefined) throw new Error(`No current mask for ${annotationId}`);
    return annotation.origin;
}
