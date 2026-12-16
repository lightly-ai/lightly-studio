import type { PixelMask } from './types';

/** One annotation's mask change. `before` is null for a create, `after` is null for a delete. */
export interface MaskChange {
    id: string;
    before: PixelMask | null;
    after: PixelMask | null;
}

function gainsPixels(change: MaskChange): boolean {
    if (change.after === null) return false;
    const { before, after } = change;
    if (before === null) return true;
    return after.some((isSet, index) => isSet === 1 && before[index] === 0);
}

/**
 * Orders changes so that a failure part-way leaves an overlap, never a lost pixel: annotations
 * that gain pixels first, then those that only lose pixels, then deletes. Keeps the input order
 * within each group.
 */
export function orderMaskChanges(changes: MaskChange[]): MaskChange[] {
    const gainers = changes.filter(gainsPixels);
    const deletes = changes.filter((change) => change.after === null);
    const losers = changes.filter(
        (change) => !gainers.includes(change) && !deletes.includes(change)
    );
    return [...gainers, ...losers, ...deletes];
}
