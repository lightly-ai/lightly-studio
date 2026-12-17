import type { AnnotationsCache } from './types';

interface CreateLoadStateParams {
    cache: AnnotationsCache;
    isQueueEmpty: () => boolean;
    /** Drops the store's edits: the cache has every save. */
    dropEdits: () => void;
}

export interface LoadState {
    /** False until the first load after the creation reload: the cache may predate the saves of
     *  the previous store. */
    isLoaded(): boolean;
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
    /** True from the moment the queue becomes empty until a load or a new request. */
    let isAwaitingLoad = false;
    const unsubscribeLoaded = cache.onLoaded(handleLoaded);
    cache.reload();

    /** A load that started after the queue became empty has every save, so the edits can go. */
    function handleLoaded(): void {
        isLoaded = true;
        if (!isAwaitingLoad || !isQueueEmpty()) return;
        isAwaitingLoad = false;
        dropEdits();
    }

    return {
        isLoaded: () => isLoaded,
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
