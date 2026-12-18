import type { CardRequest, CardRequests, CardResults } from './cardRequests';
import type { MaskEditStore } from './createMaskEditStore';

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
