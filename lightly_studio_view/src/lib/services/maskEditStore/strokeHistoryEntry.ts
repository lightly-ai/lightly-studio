import type { AnnotationOrigin, EncodedMask, StrokeEdit } from './types';

/** One annotation that a stroke changed. A null mask means absent: not created yet, or deleted. */
export interface StrokeChange {
    /** The ID when the stroke ran; a placeholder for a create. */
    id: string;
    origin: AnnotationOrigin;
    before: EncodedMask | null;
    after: EncodedMask | null;
}

/** The mask that an undo or a redo puts on one annotation; null deletes it. */
export interface MaskRestore {
    id: string;
    origin: AnnotationOrigin;
    mask: EncodedMask | null;
    /** True when the entry's own stroke deleted the annotation, so the undo can re-create it. */
    isErasedByStroke: boolean;
}

export type StrokeDescription = 'Create annotation' | 'Delete annotation' | 'Edit annotation';

/**
 * The change of each annotation that a stroke edited, in stroke order. `masksBefore` has the
 * encoded mask of each annotation that had one before the stroke.
 */
export function toStrokeChanges(
    orderedEdits: [string, StrokeEdit][],
    masksBefore: ReadonlyMap<string, { encoded: EncodedMask }>
): StrokeChange[] {
    return orderedEdits.map(([id, edit]) => ({
        id,
        origin: edit.origin,
        before: masksBefore.get(id)?.encoded ?? null,
        after: edit.kind === 'mask' ? edit.encoded : null
    }));
}

/**
 * The restores that undo a stroke. `changes` is in stroke order (gainers, losers, deletes), so the
 * reverse is the safe order of the undo: what the stroke deleted or trimmed gets its pixels back
 * before the target loses them, and a created annotation is deleted last. The order never reads
 * the current masks, so an annotation whose mask the store doesn't know can't change it.
 */
export function undoRestores(changes: StrokeChange[]): MaskRestore[] {
    return [...changes].reverse().map((change) => ({
        id: change.id,
        origin: change.origin,
        mask: change.before,
        isErasedByStroke: isDelete(change)
    }));
}

/** The restores that apply a stroke again after its undo, in stroke order. */
export function redoRestores(changes: StrokeChange[]): MaskRestore[] {
    return changes.map((change) => ({
        id: change.id,
        origin: change.origin,
        mask: change.after,
        isErasedByStroke: false
    }));
}

export function strokeDescription(changes: StrokeChange[]): StrokeDescription {
    if (changes.some(isCreate)) return 'Create annotation';
    if (isEraseDelete(changes)) return 'Delete annotation';
    return 'Edit annotation';
}

/** Only a stroke that deleted an annotation can be redone. Only the eraser deletes. */
export function isEraseDelete(changes: StrokeChange[]): boolean {
    return changes.some(isDelete);
}

function isCreate(change: StrokeChange): boolean {
    return change.before === null;
}

function isDelete(change: StrokeChange): boolean {
    return change.after === null;
}
