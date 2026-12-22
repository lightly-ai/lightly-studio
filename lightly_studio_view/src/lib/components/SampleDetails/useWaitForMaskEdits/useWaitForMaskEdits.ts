import { onDestroy } from 'svelte';
import { get } from 'svelte/store';
import { onNavigate } from '$app/navigation';
import type { MaskEditStore } from '#lib/services/maskEditStore/index.ts';
import { SAVE_FEEDBACK_DELAY_MS } from '../saveFeedbackDelay';

/**
 * Makes every navigation wait until the mask edit store has sent its saves. SvelteKit runs
 * `onNavigate` callbacks after the route loaded and before it swaps the page, so nothing is
 * cancelled. Call it during component init.
 */
export function useWaitForMaskEdits(getStore: () => MaskEditStore): void {
    const pendingCleanups = new Set<() => void>();

    function showBusyCursorAfterDelay(): () => void {
        const timer = setTimeout(() => {
            document.body.style.cursor = 'progress';
        }, SAVE_FEEDBACK_DELAY_MS);
        return () => {
            clearTimeout(timer);
            document.body.style.cursor = '';
        };
    }

    async function waitFor(store: MaskEditStore): Promise<void> {
        const clearBusyCursor = showBusyCursorAfterDelay();
        pendingCleanups.add(clearBusyCursor);
        try {
            await store.whenIdle();
        } finally {
            clearBusyCursor();
            pendingCleanups.delete(clearBusyCursor);
        }
    }

    onNavigate(() => {
        const store = getStore();
        if (!get(store.isBusy)) return;
        return waitFor(store);
    });
    onDestroy(() => pendingCleanups.forEach((clear) => clear()));
}
