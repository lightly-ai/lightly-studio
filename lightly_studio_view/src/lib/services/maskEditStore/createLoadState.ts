import type { AnnotationsCache } from './types';

interface CreateLoadStateParams {
    cache: AnnotationsCache;
    isQueueEmpty: () => boolean;
    /** Drops the store's edits: the cache has every save. */
    dropEdits: () => void;
}

export interface LoadState {
    /** False before the first load after the creation reload, since the cache may predate the
     *  saves of the previous store, and after a failure until the next load. */
    acceptsStrokes(): boolean;
    /** False after a failure until the next load: the edits may show a trim that the server never
     *  got, so a card delete or a move could remove the only stored copy of a pixel. */
    acceptsCardRequests(): boolean;
    /** Call it when a request fails. The next load ends the failure and drops the edits. */
    markFailed(): void;
    /** Reloads unless a load is in flight, so a failed load doesn't refuse strokes for good. */
    reloadForRefusal(): void;
    /** Call it when the request queue becomes empty. Reloads, and the next load drops the edits. */
    markQueueEmpty(): void;
    /** Call it when the store queues requests. A load before they finish keeps the edits. */
    markQueued(): void;
    /** Stops listening to the cache. */
    stop(): void;
}

/**
 * Tracks the loads of the store's cache: the first load, and the load that drops the edits once
 * the cache has caught up. Reloads at once, to cancel the loads that started earlier, so the first
 * load after it has the saves of the previous store.
 */
export function createLoadState({
    cache,
    isQueueEmpty,
    dropEdits
}: CreateLoadStateParams): LoadState {
    let isLoaded = false;
    let isFailed = false;
    /** True from the moment the queue becomes empty until a load or a new request. */
    let isAwaitingLoad = false;
    const unsubscribeLoaded = cache.onLoaded(handleLoaded);
    cache.reload();

    /** A load that started after the queue became empty has every save, so the edits can go.
     *  Nothing is queued after a failure, so its load always drops them. */
    function handleLoaded(): void {
        const isCaughtUp = isFailed || (isAwaitingLoad && isQueueEmpty());
        isLoaded = true;
        isFailed = false;
        if (!isCaughtUp) return;
        isAwaitingLoad = false;
        dropEdits();
    }

    return {
        acceptsStrokes: () => isLoaded && !isFailed,
        acceptsCardRequests: () => !isFailed,
        markFailed() {
            isFailed = true;
        },
        reloadForRefusal() {
            if (!cache.isLoading()) cache.reload();
        },
        markQueueEmpty() {
            isAwaitingLoad = true;
            cache.reload();
        },
        markQueued() {
            isAwaitingLoad = false;
        },
        stop: unsubscribeLoaded
    };
}
