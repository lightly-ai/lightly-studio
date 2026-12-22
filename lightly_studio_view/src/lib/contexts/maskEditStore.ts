import { getContext, hasContext, setContext } from 'svelte';
import type { Readable } from 'svelte/store';
import type { MaskEditStore } from '#lib/services/maskEditStore/index.ts';

const MASK_EDIT_STORE_KEY = 'mask-edit-store';

/** Shares the mask edit store of the shown sample with the component subtree. */
export function setMaskEditStoreContext(current: Readable<MaskEditStore>): void {
    setContext(MASK_EDIT_STORE_KEY, current);
}

/** Returns the mask edit store of the shown sample, or undefined outside a sample details panel. */
export function useMaskEditStore(): Readable<MaskEditStore> | undefined {
    if (!hasContext(MASK_EDIT_STORE_KEY)) return undefined;
    return getContext<Readable<MaskEditStore>>(MASK_EDIT_STORE_KEY);
}
