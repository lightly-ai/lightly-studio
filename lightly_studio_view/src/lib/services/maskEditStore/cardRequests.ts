import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type { AnnotationOrigin, MaskEdit, MaskEdits } from './types';

export interface CardRequest<T> {
    send: () => Promise<T>;
    /** The annotation this request deletes, of any type. The store marks it deleted in `edits` at once. */
    deletes?: string;
}

/** The requests of one card action, with the result type of each. */
export type CardRequests<T extends unknown[]> = { [K in keyof T]: CardRequest<T[K]> };

/** One promise for each request of `CardRequests<T>`. */
export type CardResults<T extends unknown[]> = { [K in keyof T]: Promise<T[K]> };

/**
 * The deleted mark of each annotation that the requests delete. An annotation that neither the
 * edits nor the cache has gets no mark: no stroke can trim it and the screen doesn't show its mask.
 */
export function toCardDeleteEdits(
    requests: CardRequest<unknown>[],
    edits: MaskEdits,
    annotations: AnnotationView[]
): [string, MaskEdit][] {
    const deleteEdits: [string, MaskEdit][] = [];
    for (const { deletes } of requests) {
        if (deletes === undefined) continue;
        const origin = knownOrigin(deletes, edits, annotations);
        if (origin !== null) deleteEdits.push([deletes, { kind: 'deleted', origin }]);
    }
    return deleteEdits;
}

function knownOrigin(
    annotationId: string,
    edits: MaskEdits,
    annotations: AnnotationView[]
): AnnotationOrigin | null {
    const edit = edits.get(annotationId);
    if (edit !== undefined) return edit.origin;
    const annotation = annotations.find((candidate) => candidate.sample_id === annotationId);
    return annotation === undefined ? null : { kind: 'existing', annotation };
}
