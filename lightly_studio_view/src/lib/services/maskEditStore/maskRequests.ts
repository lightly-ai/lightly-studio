import type { AnnotationOrigin, EncodedMask, MaskEdit } from './types';

/** One server call of the store. */
export type MaskRequest =
    | { kind: 'create'; annotationId: string; origin: AnnotationOrigin; mask: EncodedMask }
    | { kind: 'update'; annotationId: string; mask: EncodedMask }
    | { kind: 'remove'; annotationId: string };

/** The request of a stroke for one edit. The edit of `createdId` gets a create. */
export function toStrokeRequest(
    annotationId: string,
    edit: MaskEdit,
    createdId: string | null
): MaskRequest {
    if (edit.kind === 'deleted') return { kind: 'remove', annotationId };
    if (annotationId === createdId) {
        return { kind: 'create', annotationId, origin: edit.origin, mask: edit.encoded };
    }
    return { kind: 'update', annotationId, mask: edit.encoded };
}
