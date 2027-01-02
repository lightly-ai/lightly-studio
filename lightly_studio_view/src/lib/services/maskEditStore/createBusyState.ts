import { readonly, writable, type Readable } from 'svelte/store';

/** A stroke that has ended but waits for its class. The store is busy until it closes. */
export interface OpenStroke {
    /** Ends the wait: the tool cancelled or unmounted. Safe to call twice. */
    close(): void;
    readonly isClosed: boolean;
}

export interface BusyState {
    /** True while a stroke is open or the request queue is not empty. */
    isBusy: Readable<boolean>;
    /** Resolves once the store is idle, also counting strokes and requests added while it waits. */
    whenIdle(): Promise<void>;
    openStroke(): OpenStroke;
    /** Call it when the request queue changes. */
    refresh(): void;
}

/** Tracks whether the store is idle: no open stroke and an empty request queue. */
export function createBusyState(isQueueEmpty: () => boolean): BusyState {
    const isBusy = writable(false);
    let idleWaiters: (() => void)[] = [];
    let openStrokeCount = 0;

    function isIdle(): boolean {
        return openStrokeCount === 0 && isQueueEmpty();
    }

    function refresh(): void {
        const idle = isIdle();
        if (idle) {
            // Before `isBusy.set`, so a subscriber that throws can't leave a waiter unresolved.
            const waiters = idleWaiters;
            idleWaiters = [];
            for (const resolve of waiters) resolve();
        }
        isBusy.set(!idle);
    }

    function whenIdle(): Promise<void> {
        if (isIdle()) return Promise.resolve();
        return new Promise((resolve) => idleWaiters.push(resolve));
    }

    function openStroke(): OpenStroke {
        let isClosed = false;
        openStrokeCount += 1;
        refresh();
        return {
            close() {
                if (isClosed) return;
                isClosed = true;
                openStrokeCount -= 1;
                refresh();
            },
            get isClosed() {
                return isClosed;
            }
        };
    }

    return { isBusy: readonly(isBusy), whenIdle, openStroke, refresh };
}
