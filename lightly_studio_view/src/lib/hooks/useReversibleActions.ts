import { get, readonly, writable } from 'svelte/store';
import { annotationIds } from '$lib/services/annotationIdMap';

export type ReversibleActionCallback = () => void | Promise<void>;

export interface ReversibleAction {
    id: string;
    description: string;
    execute: ReversibleActionCallback;
    /** Applies the action again after its undo. An action without it cannot be redone. */
    redo?: ReversibleActionCallback;
    timestamp: Date;
    groupId: string;
}

const MAX_ENTRIES = 50;

const undoStack = writable<ReversibleAction[]>([]);
const redoStack = writable<ReversibleAction[]>([]);
const reversibleActions = readonly(undoStack);
const redoableActions = readonly(redoStack);

// The callbacks of an undo or a redo edit data and may add history entries on the way.
// Those must not clear the redo stack.
let isApplyingHistory = false;

async function applyHistory(callback: ReversibleActionCallback) {
    isApplyingHistory = true;
    try {
        await callback();
    } finally {
        isApplyingHistory = false;
    }
}

function addReversibleAction(action: ReversibleAction) {
    undoStack.update((actions) => [action, ...actions].slice(0, MAX_ENTRIES));
    // A new edit makes the undone edits obsolete.
    redoStack.set([]);
}

async function undo() {
    const action = get(undoStack)[0];
    if (!action) return;
    await applyHistory(action.execute);
    undoStack.update((actions) => actions.slice(1));
    // An action without `redo` cannot be redone, and it invalidates the entries undone before.
    redoStack.update((actions) => (action.redo ? [action, ...actions].slice(0, MAX_ENTRIES) : []));
}

async function redo() {
    const action = get(redoStack)[0];
    if (!action?.redo) return;
    await applyHistory(action.redo);
    redoStack.update((actions) => actions.slice(1));
    undoStack.update((actions) => [action, ...actions].slice(0, MAX_ENTRIES));
}

function invalidateRedo() {
    if (isApplyingHistory) return;
    redoStack.set([]);
}

function clearReversibleActions() {
    undoStack.set([]);
    redoStack.set([]);
    annotationIds.reset();
}

function clearReversibleActionsByGroupId(groupId: string) {
    undoStack.update((actions) => actions.filter((action) => action.groupId !== groupId));
    redoStack.update((actions) => actions.filter((action) => action.groupId !== groupId));
}

function hasReversibleActions() {
    return get(undoStack).length > 0;
}

export const useReversibleActions = () => ({
    reversibleActions,
    redoableActions,
    addReversibleAction,
    undo,
    redo,
    invalidateRedo,
    clearReversibleActions,
    clearReversibleActionsByGroupId,
    hasReversibleActions
});
