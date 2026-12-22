import { annotationIds } from '#lib/services/annotationIdMap.ts';
import type { CardRequest, CardRequests, CardResults } from './cardRequests';
import type { MaskEditStore } from './createMaskEditStore';

interface CreateCardDeleteParams<Options> {
    store: MaskEditStore | undefined;
    collectionId: string;
    deleteAnnotation: (
        annotationId: string,
        annotationType: string,
        collectionId: string,
        options?: Options
    ) => Promise<void>;
}

/**
 * Sends the requests of one card action through the store's queue, in one step. Without a store
 * (point cloud workspace) it sends them directly, one after the other, and a failure rejects the
 * requests after it without sending them, as the queue does.
 */
export function sendCardRequests<T extends unknown[]>(
    store: MaskEditStore | undefined,
    requests: CardRequests<T>
): CardResults<T> {
    if (store) return store.queueRequests(requests);
    const cardRequests: CardRequest<unknown>[] = requests;
    let previous: Promise<unknown> = Promise.resolve();
    return cardRequests.map(
        ({ send }) => (previous = previous.then(() => send()))
    ) as CardResults<T>;
}

/** Sends the one request of a card action, or of its undo or redo, as `sendCardRequests` does. */
export function sendCardRequest<T>(
    store: MaskEditStore | undefined,
    request: CardRequest<T>
): Promise<T> {
    const [result] = sendCardRequests<[T]>(store, [request]);
    return result;
}

/**
 * Returns the delete of a card action, or of its undo or redo, bound to the store and the
 * collection of the sample shown when the action starts. It sends the annotation's current ID,
 * which an undo queued before it can change.
 */
export function createCardDelete<Options>({
    store,
    collectionId,
    deleteAnnotation
}: CreateCardDeleteParams<Options>) {
    return (id: string, type: string, options?: Options): Promise<void> =>
        sendCardRequest(store, {
            send: () => deleteAnnotation(annotationIds.resolve(id), type, collectionId, options),
            deletes: id
        });
}
