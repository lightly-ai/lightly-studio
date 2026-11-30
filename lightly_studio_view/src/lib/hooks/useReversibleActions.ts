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

// The callbacks call the annotation mutation hooks, which call invalidateRedo().
// Those calls must not clear the redo stack.
let isApplyingHistory = false;

// Counts the edits. A change while a callback runs means an independent edit was added meanwhile.
// The callbacks never add edits themselves.
let addedActionCount = 0;

async function applyHistory(callback: ReversibleActionCallback) {
    isApplyingHistory = true;
    try {
        await callback();
    } finally {
        isApplyingHistory = false;
    }
}

function addReversibleAction(action: ReversibleAction) {
    addedActionCount++;
    // The edit request may still fail. The mutation hooks call invalidateRedo() when it succeeds.
    undoStack.update((actions) => [action, ...actions].slice(0, MAX_ENTRIES));
}

async function undo() {
    const action = get(undoStack)[0];
    if (!action) return;
    const countBefore = addedActionCount;
    await applyHistory(action.execute);
    // A clear while the callback ran removed the entry.
    if (!get(undoStack).includes(action)) return;
    undoStack.update((actions) => actions.filter((entry) => entry !== action));
    if (addedActionCount !== countBefore) {
        // The edit added meanwhile invalidates every undone entry, and its own invalidation
        // was suppressed.
        redoStack.set([]);
        return;
    }
    // An action without `redo` cannot be redone, and it invalidates the entries undone before.
    redoStack.update((actions) => (action.redo ? [action, ...actions].slice(0, MAX_ENTRIES) : []));
}

async function redo() {
    const action = get(redoStack)[0];
    if (!action?.redo) return;
    const countBefore = addedActionCount;
    await applyHistory(action.redo);
    // A clear or a new edit while the callback ran removed the entry.
    if (!get(redoStack).includes(action)) return;
    redoStack.update((actions) => actions.filter((entry) => entry !== action));
    undoStack.update((actions) => [action, ...actions].slice(0, MAX_ENTRIES));
    if (addedActionCount !== countBefore) redoStack.set([]);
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
