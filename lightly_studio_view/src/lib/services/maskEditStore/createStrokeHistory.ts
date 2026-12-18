import { v4 as uuidv4 } from 'uuid';
import { decodeRLEToBinaryMask } from '$lib/components/SampleAnnotation/utils';
import { useReversibleActions } from '$lib/hooks';
import { toCalledRequest, type MaskRequest, type MaskRequestCall } from './maskRequests';
import {
    isEraseDelete,
    redoRestores,
    strokeDescription,
    undoRestores,
    type MaskRestore,
    type StrokeChange
} from './strokeHistoryEntry';
import type { MaskEdit, PixelMask } from './types';

interface CreateStrokeHistoryParams {
    size: { width: number; height: number };
    /** The current ID of an annotation that had this ID. */
    resolveId: (annotationId: string) => string;
    currentMask: (annotationId: string) => PixelMask | null;
    /** True while a card deletes the annotation: an undo or a redo on it would fail. */
    isDeletedByCard: (annotationId: string) => boolean;
    /** Writes the edits into the store's edits and queues the requests, in one step. */
    queueEdits: (orderedEdits: [string, MaskEdit][], requests: MaskRequest[]) => void;
    /** False while the store refuses undo and redo: before its first load, after a failure until
     *  its reload, and after destroy. */
    acceptsUndo: () => boolean;
    /** Called when the store refuses an undo or a redo. */
    onUndoRefused: () => void;
}

export interface StrokeHistory {
    /** Clears redo and adds the undo entry of a stroke. Returns the entry's ID. */
    addEntry(changes: StrokeChange[]): string;
    /** Removes the entries with these IDs from the undo and the redo stack. */
    removeEntries(entryIds: string[]): void;
}

/** The group of the undo entries of the strokes. */
export const MASK_EDIT_UNDO_GROUP_ID = 'mask-edit';
const UNDO_REFUSED_MESSAGE = 'The mask edit store refuses undo and redo now.';
const DELETED_BY_CARD_MESSAGE = 'A card deletes an annotation that this undo or redo changes.';

/** The undo entries of the strokes of one store. Their undo and redo go through the store. */
export function createStrokeHistory({
    size,
    resolveId,
    currentMask,
    isDeletedByCard,
    queueEdits,
    acceptsUndo,
    onUndoRefused
}: CreateStrokeHistoryParams): StrokeHistory {
    const { addReversibleAction, invalidateRedo, removeReversibleActions } = useReversibleActions();

    function addEntry(changes: StrokeChange[]): string {
        const id = `${MASK_EDIT_UNDO_GROUP_ID}-${uuidv4()}`;
        // The entry appears before the save, so a redo must not run between the stroke and its save.
        invalidateRedo();
        addReversibleAction({
            id,
            description: strokeDescription(changes),
            execute: () => restore(undoRestores(changes)),
            redo: isEraseDelete(changes) ? () => restore(redoRestores(changes)) : undefined,
            timestamp: new Date(),
            groupId: MASK_EDIT_UNDO_GROUP_ID
        });
        return id;
    }

    /**
     * Writes the restored masks into the edits at once and queues their requests in the given
     * order. Resolves when the requests are done; rejects when one fails or the store refuses undo.
     * Sends nothing when a card deletes one of the annotations: the entry stays for a later try.
     */
    async function restore(restores: MaskRestore[]): Promise<void> {
        if (!acceptsUndo()) {
            onUndoRefused();
            throw new Error(UNDO_REFUSED_MESSAGE);
        }
        const current = restores.map((maskRestore) => ({
            ...maskRestore,
            id: resolveId(maskRestore.id)
        }));
        if (current.some(({ id }) => isDeletedByCard(id))) throw new Error(DELETED_BY_CARD_MESSAGE);
        // The kind of each request is fixed now, before the edits change. Later strokes never change it.
        const steps = current.map((maskRestore) =>
            toCalledRequest<void>(restoreRequest(maskRestore))
        );
        queueEdits(
            current.map((maskRestore) => [maskRestore.id, restoredEdit(maskRestore)]),
            steps.map((step) => step.request)
        );
        await Promise.all(steps.map((step) => step.done));
    }

    function restoreRequest({ id, origin, mask, isErasedByStroke }: MaskRestore): MaskRequestCall {
        if (mask === null) return { kind: 'remove', annotationId: id };
        if (isErasedByStroke && currentMask(id) === null) {
            return { kind: 'recreate', annotationId: id, origin, mask };
        }
        // Fails when the annotation is gone: the store re-creates only what its own stroke erased.
        return { kind: 'update', annotationId: id, mask };
    }

    function restoredEdit({ mask, origin }: MaskRestore): MaskEdit {
        if (mask === null) return { kind: 'deleted', origin };
        const pixels = decodeRLEToBinaryMask(mask.rle, size.width, size.height);
        return { kind: 'mask', pixels, encoded: mask, origin };
    }

    return { addEntry, removeEntries: removeReversibleActions };
}
