import type { AnnotationOrigin, EncodedMask, MaskEdit } from './types';

/** One server call of the store. */
export type MaskRequestCall =
    | { kind: 'create'; annotationId: string; origin: AnnotationOrigin; mask: EncodedMask }
    /** An undo re-creates an annotation that its own stroke deleted. */
    | { kind: 'recreate'; annotationId: string; origin: AnnotationOrigin; mask: EncodedMask }
    | { kind: 'update'; annotationId: string; mask: EncodedMask }
    | { kind: 'remove'; annotationId: string }
    /** A request of a card action, of any annotation type. `deletes` as in `CardRequest`. */
    | { kind: 'card'; send: () => Promise<unknown>; deletes?: string };

/** Settles the promise that the undo, redo or card action which queued a request waits for. */
interface RequestCaller {
    resolve: (value: unknown) => void;
    reject: (reason: unknown) => void;
}

export type MaskRequest = MaskRequestCall & {
    /** Set when an undo, a redo or a card action queued the request. These report a failure
     *  through the promise, so the store shows no toast. */
    caller: RequestCaller | null;
    /** The undo entry of the stroke that queued the request; null for the other requests. */
    strokeEntryId: string | null;
};

/** A request of an undo, a redo or a card action, and the promise that settles with it. */
export interface CalledRequest<T> {
    request: MaskRequest;
    done: Promise<T>;
}

/** The request of a stroke for one edit. The edit of `createdId` gets a create. */
export function toStrokeRequest(
    annotationId: string,
    edit: MaskEdit,
    createdId: string | null,
    strokeEntryId: string
): MaskRequest {
    return { ...toStrokeRequestCall(annotationId, edit, createdId), caller: null, strokeEntryId };
}

export function toCalledRequest<T>(call: MaskRequestCall): CalledRequest<T> {
    // Not Promise.withResolvers: Safari has it only from 17.4. The executor runs at once.
    let request!: MaskRequest;
    const done = new Promise<T>((resolve, reject) => {
        const caller = { resolve: (value: unknown) => resolve(value as T), reject };
        request = { ...call, caller, strokeEntryId: null };
    });
    return { request, done };
}

/** The undo entries of the strokes with a dropped request, except the stroke of the failed one. */
export function strokeEntryIdsAfter(failed: MaskRequest, dropped: MaskRequest[]): string[] {
    const entryIds = dropped.flatMap(({ strokeEntryId }) =>
        strokeEntryId === null || strokeEntryId === failed.strokeEntryId ? [] : [strokeEntryId]
    );
    return [...new Set(entryIds)];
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
