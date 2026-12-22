export interface UseDelayedFlagReturn {
    readonly current: boolean;
}

// Becomes true only after the flag stays true for `showDelayMs`, and becomes false at once. This
// keeps a progress hint from flashing for work that ends fast.
export function useDelayedFlag(getFlag: () => boolean, showDelayMs: number): UseDelayedFlagReturn {
    let shown = $state(false);
    $effect(() => {
        if (!getFlag()) {
            shown = false;
            return;
        }
        const timer = setTimeout(() => {
            shown = true;
        }, showDelayMs);
        return () => clearTimeout(timer);
    });
    return {
        get current() {
            return shown;
        }
    };
}
