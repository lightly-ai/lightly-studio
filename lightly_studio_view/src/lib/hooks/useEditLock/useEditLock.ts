import { derived, readonly, writable, type Readable } from 'svelte/store';

/**
 * Whether the open sample can be edited. `pending` suspends edit mode until the answer is known.
 * `locked` ends it.
 */
export type EditLock = 'open' | 'pending' | 'locked';

interface UseEditLockReturn {
    /** The most restrictive lock of all holders. */
    editLock: Readable<EditLock>;
    /** True while `pending` or `locked`. */
    isEditLocked: Readable<boolean>;
    /** Sets the lock of `holder`. Without a holder, sets the lock that no component holds. */
    setEditLock: (lock: EditLock, holder?: symbol) => void;
    /** Removes the lock of `holder`, so it no longer restricts editing. */
    releaseEditLock: (holder: symbol) => void;
}

const RESTRICTION: Record<EditLock, number> = { open: 0, pending: 1, locked: 2 };
const UNHELD = Symbol('unheld edit lock');

// Global, not a context: the app header has an edit button and is outside the sample views.
// Each holder keeps its own lock, so a holder that unmounts cannot open the lock of another.
const locksByHolder = new Map<symbol, EditLock>();
const editLock = writable<EditLock>('open');
const isEditLocked = derived(editLock, (lock) => lock !== 'open');

const updateEditLock = () => {
    const strictest = [...locksByHolder.values()].reduce<EditLock>(
        (current, lock) => (RESTRICTION[lock] > RESTRICTION[current] ? lock : current),
        'open'
    );
    editLock.set(strictest);
};

const setEditLock = (lock: EditLock, holder: symbol = UNHELD) => {
    locksByHolder.set(holder, lock);
    updateEditLock();
};

const releaseEditLock = (holder: symbol) => {
    locksByHolder.delete(holder);
    updateEditLock();
};

/** Reads and sets the edit lock. A component that sets it uses `holdEditLock`. */
export function useEditLock(): UseEditLockReturn {
    return { editLock: readonly(editLock), isEditLocked, setEditLock, releaseEditLock };
}
