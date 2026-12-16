import { onDestroy } from 'svelte';
import { useEditLock, type EditLock } from '$lib/hooks/useEditLock/useEditLock';

/**
 * Keeps the edit lock at `getLock()` while the calling component is mounted, then opens it.
 * Only one mounted component can hold the lock.
 * Use `pending` only until the first answer is known. A change from `open` to `pending` stops
 * edit mode, and the edit tools then discard the work that is not saved.
 */
export function holdEditLock(getLock: () => EditLock): void {
    const { setEditLock } = useEditLock();
    // Before the DOM update, so the edit tools of a locked sample do not show for a moment.
    $effect.pre(() => setEditLock(getLock()));
    // Not the cleanup of the effect: that also runs between two values and opens the lock.
    onDestroy(() => setEditLock('open'));
}
