import { onDestroy } from 'svelte';
import { useEditLock, type EditLock } from '#lib/hooks/useEditLock/useEditLock.ts';

/**
 * Keeps a lock at `getLock()` while the calling component is mounted, then removes it.
 * When several components hold a lock, the most restrictive one applies.
 * Use `pending` only until the first answer is known. A change from `open` to `pending` stops
 * edit mode, and the edit tools then discard the work that is not saved.
 */
export function holdEditLock(getLock: () => EditLock): void {
    const { setEditLock, releaseEditLock } = useEditLock();
    const holder = Symbol('edit lock holder');
    // Before the DOM update, so the edit tools of a locked sample do not show for a moment.
    $effect.pre(() => setEditLock(getLock(), holder));
    // Not the cleanup of the effect: that also runs between two values and opens the lock.
    onDestroy(() => releaseEditLock(holder));
}
