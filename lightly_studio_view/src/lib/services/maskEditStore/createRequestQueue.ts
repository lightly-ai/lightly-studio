export interface RequestQueue<T> {
    push(items: T[]): void;
    /** Removes the items not sent yet and returns them. */
    dropPending(): T[];
    /** True when no item is in flight or queued. */
    isEmpty(): boolean;
}

interface RequestQueueParams<T> {
    send: (item: T) => Promise<void>;
    /** Must not throw: a throw leaves the queue busy for good. */
    onFailure: (item: T, error: unknown) => void;
    /** Runs each time the queue goes from busy to empty. Must not throw. */
    onEmpty: () => void;
}

/**
 * Sends one item at a time, in order. A failed item goes to `onFailure`, then the queue sends
 * what is left. `onFailure` may call `dropPending` to stop the rest.
 */
export function createRequestQueue<T>({
    send,
    onFailure,
    onEmpty
}: RequestQueueParams<T>): RequestQueue<T> {
    const pending: T[] = [];
    let isSending = false;

    async function sendPending(): Promise<void> {
        isSending = true;
        while (pending.length > 0) {
            const item = pending.shift() as T;
            try {
                await send(item);
            } catch (error) {
                onFailure(item, error);
            }
        }
        isSending = false;
        onEmpty();
    }

    return {
        push(items) {
            pending.push(...items);
            if (!isSending && pending.length > 0) void sendPending();
        },
        dropPending() {
            return pending.splice(0);
        },
        isEmpty() {
            return !isSending && pending.length === 0;
        }
    };
}
