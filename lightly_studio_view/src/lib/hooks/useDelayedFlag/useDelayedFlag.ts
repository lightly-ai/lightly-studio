import { derived, type Readable } from 'svelte/store';

// Becomes true only after the flag stays true for `showDelayMs`, and becomes false at once. This
// keeps a progress hint from flashing for work that ends fast.
export function useDelayedFlag(flag: Readable<boolean>, showDelayMs: number): Readable<boolean> {
    return derived(
        flag,
        ($flag, set) => {
            if (!$flag) {
                set(false);
                return;
            }
            const timer = setTimeout(() => set(true), showDelayMs);
            return () => clearTimeout(timer);
        },
        false
    );
}
