import { get, readonly, writable } from 'svelte/store';
import { annotationIds } from '#lib/services/annotationIdMap.ts';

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

/** Options of an edit request that a mutation hook sends. */
export interface EditRequestOptions {
    /** True for a request that an undo or a redo sends. It does not invalidate the redo stack. */
    fromHistory?: boolean;
}

/** The options of each request in an undo or a redo callback. */
export const HISTORY_REQUEST: EditRequestOptions = { fromHistory: true };

const MAX_ENTRIES = 50;

const undoStack = writable<ReversibleAction[]>([]);
const redoStack = writable<ReversibleAction[]>([]);
const reversibleActions = readonly(undoStack);
const redoableActions = readonly(redoStack);

// True while an undo or a redo callback runs. The callbacks send their requests with
// HISTORY_REQUEST, so each invalidateRedo() call in this time comes from an independent edit.
let isApplyingHistory = false;

// An independent edit that succeeds while a callback runs invalidates the redo stack. The step
// applies the invalidation when the callback is complete, because the step changes the stacks.
let isRedoInvalidatedDuringStep = false;

// Counts the edits. A change while a callback runs means an independent edit was added meanwhile.
// The callbacks never add edits themselves.
let addedActionCount = 0;

// Changes on each clear, e.g. on navigation. An edit request that started before the clear
// compares it, so that its entry does not go into the history of another view.
let historyGeneration = 0;

async function applyHistory(callback: ReversibleActionCallback) {
    isApplyingHistory = true;
    isRedoInvalidatedDuringStep = false;
    try {
        await callback();
    } finally {
        isApplyingHistory = false;
    }
}

/**
 * Adds an edit to the undo stack. Give `undoStackBefore`, the undo stack when the edit started,
 * for an edit that takes long: the edits added since are newer, so they are undone first.
 */
function addReversibleAction(action: ReversibleAction, undoStackBefore?: ReversibleAction[]) {
    addedActionCount++;
    // The edit request may still fail. The mutation hooks call invalidateRedo() when it succeeds.
    undoStack.update((actions) =>
        undoStackBefore
            ? insertBelowNewEntries(actions, undoStackBefore, action)
            : [action, ...actions].slice(0, MAX_ENTRIES)
    );
}

async function undo() {
    const action = get(undoStack)[0];
    if (!action) return;
    const countBefore = addedActionCount;
    await applyHistoryStep(action.execute, countBefore);
    // A clear while the callback ran removed the entry.
    if (!get(undoStack).includes(action)) return;
    undoStack.update((actions) => actions.filter((entry) => entry !== action));
    if (isRedoInvalidatedSince(countBefore)) {
        // An edit made meanwhile invalidates every undone entry.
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
    const undoStackBefore = get(undoStack);
    await applyHistoryStep(action.redo, countBefore);
    // A clear while the callback ran removed the entry.
    if (!get(redoStack).includes(action)) return;
    redoStack.update((actions) => actions.filter((entry) => entry !== action));
    const isActionAdded = addedActionCount !== countBefore;
    if (isActionAdded) {
        // The edits added meanwhile are newer than the redone entry, so they are undone first.
        undoStack.update((actions) => insertBelowNewEntries(actions, undoStackBefore, action));
    } else {
        undoStack.update((actions) => [action, ...actions].slice(0, MAX_ENTRIES));
    }
    // An edit made meanwhile invalidates the entries that are still undone.
    if (isRedoInvalidatedSince(countBefore)) {
        redoStack.set([]);
    }
}

/** Runs an undo or a redo callback. When it fails, the failed entry stays on its stack, but an
 *  edit made meanwhile still clears the redo stack, a failed redo entry with it. */
async function applyHistoryStep(callback: ReversibleActionCallback, countBefore: number) {
    try {
        await applyHistory(callback);
    } catch (error) {
        if (isRedoInvalidatedSince(countBefore)) redoStack.set([]);
        throw error;
    }
}

/** True when an edit was added or invalidated the redo stack since the step started. */
function isRedoInvalidatedSince(countBefore: number): boolean {
    return addedActionCount !== countBefore || isRedoInvalidatedDuringStep;
}

function insertBelowNewEntries(
    actions: ReversibleAction[],
    actionsBefore: ReversibleAction[],
    action: ReversibleAction
): ReversibleAction[] {
    const firstOldIndex = actions.findIndex((entry) => actionsBefore.includes(entry));
    const insertIndex = firstOldIndex === -1 ? actions.length : firstOldIndex;
    return [...actions.slice(0, insertIndex), action, ...actions.slice(insertIndex)].slice(
        0,
        MAX_ENTRIES
    );
}

/** Call it after a successful edit request that an undo or a redo did not send. */
function invalidateRedo() {
    if (isApplyingHistory) {
        isRedoInvalidatedDuringStep = true;
        return;
    }
    redoStack.set([]);
}

function clearReversibleActions() {
    historyGeneration++;
    undoStack.set([]);
    redoStack.set([]);
    annotationIds.reset();
}

function clearReversibleActionsByGroupId(groupId: string) {
    undoStack.update((actions) => actions.filter((action) => action.groupId !== groupId));
    redoStack.update((actions) => actions.filter((action) => action.groupId !== groupId));
}

/** Removes the entries with these IDs from the undo and the redo stack. */
function removeReversibleActions(ids: string[]) {
    const removedIds = new Set(ids);
    undoStack.update((actions) => actions.filter((action) => !removedIds.has(action.id)));
    redoStack.update((actions) => actions.filter((action) => !removedIds.has(action.id)));
}

function hasReversibleActions() {
    return get(undoStack).length > 0;
}

function getHistoryGeneration() {
    return historyGeneration;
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
    removeReversibleActions,
    hasReversibleActions,
    getHistoryGeneration
});
