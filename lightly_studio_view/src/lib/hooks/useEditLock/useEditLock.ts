import { derived, readonly, writable, type Readable } from 'svelte/store';

/**
 * Whether the open sample can be edited. `pending` suspends edit mode until the answer is known.
 * `locked` ends it.
 */
export type EditLock = 'open' | 'pending' | 'locked';

interface UseEditLockReturn {
    editLock: Readable<EditLock>;
    /** True while `pending` or `locked`. */
    isEditLocked: Readable<boolean>;
    setEditLock: (lock: EditLock) => void;
}

// Global, not a context: the app header has an edit button and is outside the sample views.
const editLock = writable<EditLock>('open');
const isEditLocked = derived(editLock, (lock) => lock !== 'open');

/** Reads and sets the edit lock. A component that sets it uses `holdEditLock`. */
export function useEditLock(): UseEditLockReturn {
    return { editLock: readonly(editLock), isEditLocked, setEditLock: editLock.set };
}
