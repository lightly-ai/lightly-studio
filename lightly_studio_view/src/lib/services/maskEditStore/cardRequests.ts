import type { MaskEdit } from './types';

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
 * The deleted mark of each annotation that the requests delete. The mark needs no origin: the
 * store may not know the annotation yet, for example one that a card undo re-created.
 */
export function toCardDeleteEdits(requests: CardRequest<unknown>[]): [string, MaskEdit][] {
    return requests.flatMap(({ deletes }) =>
        deletes === undefined ? [] : [[deletes, { kind: 'deleted', origin: null }]]
    );
}
