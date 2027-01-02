import { untrack } from 'svelte';
import { readable, writable, type Readable } from 'svelte/store';

/**
 * A fixed hook parameter, or a getter for a parameter that changes while the component lives.
 *
 * A hook that gets a getter must run in a component or an effect root.
 */
export type HookParam<T> = T | (() => T);

export function toParamGetter<T>(param: HookParam<T>): () => T {
    return isGetter(param) ? param : () => param;
}

/** The store updates before the effects that the component creates after this call. */
export function toParamStore<T>(param: HookParam<T>): Readable<T> {
    if (!isGetter(param)) return readable(param);
    const store = writable(untrack(param));
    watchParam(param, store.set);
    return store;
}

/** Calls `onValue` now, and before the DOM update of each change of the parameter. */
export function watchParam<T>(param: HookParam<T>, onValue: (value: T) => void): void {
    if (!isGetter(param)) {
        onValue(param);
        return;
    }
    const value = $derived(param());
    $effect.pre(() => {
        const current = value;
        untrack(() => onValue(current));
    });
}

function isGetter<T>(param: HookParam<T>): param is () => T {
    return typeof param === 'function';
}
