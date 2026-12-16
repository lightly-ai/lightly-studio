import type { AnnotationOrigin, EncodedMask, MaskEdit } from './types';

/** One server call of the store. */
export type MaskRequestCall =
    | { kind: 'create'; annotationId: string; origin: AnnotationOrigin; mask: EncodedMask }
    /** An undo re-creates an annotation that its own stroke deleted. */
    | { kind: 'recreate'; annotationId: string; origin: AnnotationOrigin; mask: EncodedMask }
    | { kind: 'update'; annotationId: string; mask: EncodedMask }
    | { kind: 'remove'; annotationId: string };

/** Settles the promise of the undo or redo callback that queued a request. */
type HistoryStep = Pick<PromiseWithResolvers<void>, 'resolve' | 'reject'>;

export type MaskRequest = MaskRequestCall & {
    /** Set when an undo or a redo queued the request. */
    historyStep: HistoryStep | null;
};

/** A request of an undo or a redo, and the promise that settles with it. */
export interface HistoryRequest {
    request: MaskRequest;
    done: Promise<void>;
}

/** The request of a stroke for one edit. The edit of `createdId` gets a create. */
export function toStrokeRequest(
    annotationId: string,
    edit: MaskEdit,
    createdId: string | null
): MaskRequest {
    return { ...toStrokeRequestCall(annotationId, edit, createdId), historyStep: null };
}

export function toHistoryRequest(call: MaskRequestCall): HistoryRequest {
    const { promise, resolve, reject } = Promise.withResolvers<void>();
    return { request: { ...call, historyStep: { resolve, reject } }, done: promise };
}

function toStrokeRequestCall(
    annotationId: string,
    edit: MaskEdit,
    createdId: string | null
): MaskRequestCall {
    if (edit.kind === 'deleted') return { kind: 'remove', annotationId };
    if (annotationId === createdId) {
        return { kind: 'create', annotationId, origin: edit.origin, mask: edit.encoded };
    }
    return { kind: 'update', annotationId, mask: edit.encoded };
}
