import { get } from 'svelte/store';
import { encodeBinaryMaskToRLE } from '$lib/components/SampleAnnotation/utils';
import { useReversibleActions } from '$lib/hooks';
import { annotationIds } from '$lib/services/annotationIdMap';
import type { MaskEditStore } from '../createMaskEditStore';
import type { CardRequest } from '../cardRequests';
import type { PixelMask } from '../types';
import { bitsOf, setIndices } from './fakeServer';
import { PARENT_SAMPLE_ID } from './helpers';
import { pick } from './random';
import { randomStrokeInput, strokeOn } from './randomStrokes';
import {
    addRemovedPixels,
    cardIds,
    destroyCurrent,
    LABELS,
    mountStore,
    noteCallResult,
    shownPixels,
    track,
    visibleIds,
    type EntryStroke,
    type RunState,
    type StoreRecord
} from './runState';

const { reversibleActions, redoableActions, undo, redo, clearReversibleActions } =
    useReversibleActions();

const COMMIT_ON_FAILURE_PROBABILITY = 0.5;
const READ_AT_END_PROBABILITY = 0.5;
const SEGMENTATION_MASK = 'segmentation_mask';

/** One random step. Returns its trace line, or null when it can't run now. */
type Step = (state: RunState) => string | null;

function strokeStep(state: RunState): string {
    const { current } = state;
    return strokeOn(state, current, randomStrokeInput(state, current, current.store.beginStroke()));
}

function beginDragStep(state: RunState): string {
    state.drags.push({ record: state.current, start: state.current.store.beginStroke() });
    return `store ${state.current.storeIndex}: pointer down`;
}

function endDragStep(state: RunState): string | null {
    if (state.drags.length === 0) return null;
    const drag = pick(state.random, state.drags);
    state.drags = state.drags.filter((candidate) => candidate !== drag);
    const { record, start } = drag;
    return `pointer up: ${strokeOn(state, record, randomStrokeInput(state, record, start))}`;
}

function openStrokeStep(state: RunState): string {
    const { current } = state;
    const start = current.store.beginStroke();
    state.openStrokes.push({ record: current, start, open: current.store.openStroke() });
    return `store ${current.storeIndex}: open a stroke`;
}

function handOverStep(state: RunState): string | null {
    if (state.openStrokes.length === 0) return null;
    const { record, start, open } = pick(state.random, state.openStrokes);
    state.openStrokes = state.openStrokes.filter((openStroke) => openStroke.open !== open);
    const input = { ...randomStrokeInput(state, record, start), open };
    return `hand over: ${strokeOn(state, record, input)}`;
}

function closeOpenStrokeStep(state: RunState): string | null {
    if (state.openStrokes.length === 0) return null;
    const { record, open } = pick(state.random, state.openStrokes);
    open.close();
    return `store ${record.storeIndex}: close an open stroke`;
}

/** Runs an undo or a redo, as `useEditModeControls` does: one at a time. Returns the promise
 *  of the step, and the masks that the store shows before it, by annotation. */
function startHistoryStep(
    state: RunState,
    label: string,
    store: MaskEditStore,
    step: () => Promise<void>
): { done: Promise<void>; masksBefore: Map<string, number[]> } {
    const masksBefore = new Map(
        visibleIds(state, store).map((id) => [id, setIndices(bitsOf(store.currentMask(id)))])
    );
    state.isHistoryStepRunning = true;
    // The step writes its edits and queues its requests before its first await.
    const done = step().finally(() => {
        state.isHistoryStepRunning = false;
    });
    track(state, label, done);
    return { done, masksBefore };
}

/** A closed store refuses an undo or a redo of its entries: the step rejects and changes no
 *  edits, so it sends nothing. */
function runRefusedHistoryStep(
    state: RunState,
    label: string,
    record: StoreRecord,
    step: () => Promise<void>
): string {
    const editsBefore = get(record.store.edits);
    const { done } = startHistoryStep(state, label, record.store, step);
    const violation = `store ${record.storeIndex}: ${label} accepted after destroy`;
    if (get(record.store.edits) !== editsBefore) state.violations.push(violation);
    done.then(
        () => state.violations.push(violation),
        () => undefined
    );
    return `store ${record.storeIndex}: stale ${label}`;
}

/** Records the `candidates` that the store shows in no annotation after the step as removed. */
function addFreedPixels(state: RunState, store: MaskEditStore, candidates: number[]): number[] {
    const shownAfter = shownPixels(state, store);
    const freed = candidates.filter((index) => !shownAfter.has(index));
    addRemovedPixels(state, freed);
    return freed;
}

function entryStroke(state: RunState, entryId: string): EntryStroke {
    const stroke = state.entryStrokes.get(entryId);
    if (stroke === undefined) throw new Error(`No stroke for the entry ${entryId}`);
    return stroke;
}

/** An undo may remove only the stroke's pixels that it gives back to no annotation: a pixel
 *  that the stroke trimmed must stay held, whatever the order its requests land in. */
function undoStep(state: RunState): string | null {
    const entry = get(reversibleActions)[0];
    if (state.isHistoryStepRunning || entry === undefined) return null;
    const { record, strokePixels } = entryStroke(state, entry.id);
    if (record.isDestroyed) return runRefusedHistoryStep(state, 'undo', record, undo);
    startHistoryStep(state, 'undo', record.store, undo);
    const freed = addFreedPixels(state, record.store, strokePixels);
    return `undo, may remove [${freed.join(',')}]`;
}

/**
 * A redo deletes again what an erase deleted: the stroke's pixels, and its target whole, as the
 * store shows it, since a failed undo can have given the target pixels since. The target
 * follows the ID changes of its create or of an undo that re-created it.
 */
function redoStep(state: RunState): string | null {
    const entry = get(redoableActions)[0];
    if (state.isHistoryStepRunning || entry === undefined) return null;
    const { record, targetId, strokePixels } = entryStroke(state, entry.id);
    if (record.isDestroyed) return runRefusedHistoryStep(state, 'redo', record, redo);
    const { store } = record;
    const currentTargetId = annotationIds.resolve(targetId);
    const { masksBefore } = startHistoryStep(state, 'redo', store, redo);
    const isTargetDeleted = store.currentMask(currentTargetId) === null;
    const targetPixels = isTargetDeleted ? (masksBefore.get(currentTargetId) ?? []) : [];
    const freed = addFreedPixels(state, store, [...strokePixels, ...targetPixels]);
    return `redo, may remove [${freed.join(',')}]`;
}

function cardDelete(state: RunState, record: StoreRecord, annotationId: string): CardRequest<void> {
    const isQueuedAfterDestroy = record.isDestroyed;
    return {
        send: () => {
            if (isQueuedAfterDestroy) {
                state.lateCardSends.push(`store ${record.storeIndex}: card delete ${annotationId}`);
            }
            return record.api.remove(annotationId, SEGMENTATION_MASK, {});
        },
        deletes: annotationId
    };
}

function cardDeleteStep(state: RunState): string | null {
    const { current, server } = state;
    const ids = cardIds(state, current.store);
    if (ids.length === 0) return null;
    const id = pick(state.random, ids);
    addRemovedPixels(state, setIndices(bitsOf(current.store.currentMask(id))));
    // Before the first load the card may show an older mask, and the user deletes it whole.
    if (!current.hasLoaded) addRemovedPixels(state, setIndices(server.masks()[id] ?? ''));
    const [deletion] = current.store.queueRequests([cardDelete(state, current, id)]);
    track(state, `card delete ${id}`, deletion);
    return `store ${current.storeIndex}: card delete ${id}`;
}

/** A move copies the current mask to a new annotation and deletes the original. The copy
 *  holds the pixels, so the move removes none. */
function cardMoveStep(state: RunState): string | null {
    const { current } = state;
    // Known limit: before the first load a move can copy a mask older than the last saves.
    const ids = current.hasLoaded ? cardIds(state, current.store) : [];
    if (ids.length === 0) return null;
    const id = pick(state.random, ids);
    const mask = current.store.currentMask(id) as PixelMask;
    const labelName = pick(state.random, LABELS);
    const origin = { kind: 'new' as const, parentSampleId: PARENT_SAMPLE_ID, labelName };
    const copy = { rle: encodeBinaryMaskToRLE(mask), boundingBox: null };
    const [created, deletion] = current.store.queueRequests([
        { send: () => current.api.create({ ...origin, annotationSource: null }, copy, {}) },
        cardDelete(state, current, id)
    ]);
    track(state, `card move ${id}: copy`, created);
    track(state, `card move ${id}: delete`, deletion);
    return `store ${current.storeIndex}: card move ${id} ${bitsOf(mask)} to ${labelName}`;
}

function respondStep(state: RunState): string | null {
    if (!state.server.hasOpenCall()) return null;
    const result = state.server.respondOldest();
    noteCallResult(state, result);
    const gone = result.isFailed ? ', annotation gone' : '';
    return `server: answer store ${result.storeIndex}${gone}`;
}

/** A failed call commits on the server or not: the browser can't tell. */
function failStep(state: RunState): string | null {
    if (!state.server.hasOpenCall()) return null;
    const commits = state.random() < COMMIT_ON_FAILURE_PROBABILITY;
    const result = commits ? state.server.failOldestAfterCommit() : state.server.failOldest();
    noteCallResult(state, result);
    return `server: fail store ${result.storeIndex}${commits ? ' after the commit' : ''}`;
}

function startExternalLoadStep(state: RunState): string {
    state.loadingCache.startExternalLoad();
    return 'cache: another caller loads';
}

function completeLoadStep(state: RunState): string | null {
    if (!state.loadingCache.cache.isLoading()) return null;
    // The server read the load's data at some time while it was in flight.
    const readsAtEnd = state.random() < READ_AT_END_PROBABILITY;
    if (readsAtEnd) state.loadingCache.completeLoadWithNewestData();
    else state.loadingCache.completeLoadWithStartData();
    return `cache: load lands ${readsAtEnd ? 'with the newest data' : 'with an older list'}`;
}

function failLoadStep(state: RunState): string | null {
    if (!state.loadingCache.cache.isLoading()) return null;
    state.loadingCache.failLoad();
    return 'cache: load fails';
}

function whenIdleStep(state: RunState): string {
    const { current } = state;
    track(state, `whenIdle of store ${current.storeIndex}`, current.store.whenIdle());
    return `store ${current.storeIndex}: wait until idle`;
}

/** The panel waits until the store is idle, clears the undo history and shows the next page
 *  with a new store. */
function navigateStep(state: RunState): string | null {
    if (state.isNewStorePending || get(state.current.store.isBusy)) return null;
    destroyCurrent(state);
    clearReversibleActions();
    mountStore(state);
    return `navigate: store ${state.current.storeIndex}`;
}

/** The panel unmounts with its tools, so their open strokes close. */
function unmountStep(state: RunState): string | null {
    if (state.isNewStorePending) return null;
    destroyCurrent(state);
    for (const { record, open } of state.openStrokes) if (record === state.current) open.close();
    state.isNewStorePending = true;
    return `unmount store ${state.current.storeIndex}`;
}

function closedRecords(state: RunState): StoreRecord[] {
    return state.records.filter((record) => record.isDestroyed);
}

function staleStrokeStep(state: RunState): string | null {
    const closed = closedRecords(state);
    if (closed.length === 0) return null;
    const record = pick(state.random, closed);
    const input = randomStrokeInput(state, record, record.store.beginStroke());
    return `stale ${strokeOn(state, record, input)}`;
}

function staleCardStep(state: RunState): string | null {
    const closed = closedRecords(state);
    const ids = Object.keys(state.server.masks());
    if (closed.length === 0 || ids.length === 0) return null;
    const record = pick(state.random, closed);
    const id = pick(state.random, ids);
    const [deletion] = record.store.queueRequests([cardDelete(state, record, id)]);
    track(state, `stale card delete ${id}`, deletion);
    return `store ${record.storeIndex}: stale card delete ${id}`;
}

/** Each step with its weight. A step that can't run now is skipped, so a high weight on a
 *  rare step, such as a redo, only makes it run more often when it can. */
export const STEPS: [weight: number, step: Step][] = [
    [16, strokeStep],
    [3, beginDragStep],
    [3, endDragStep],
    [3, openStrokeStep],
    [3, handOverStep],
    [2, closeOpenStrokeStep],
    [6, undoStep],
    [15, redoStep],
    [3, cardDeleteStep],
    [2, cardMoveStep],
    [18, respondStep],
    [5, failStep],
    [3, startExternalLoadStep],
    [14, completeLoadStep],
    [2, failLoadStep],
    [2, whenIdleStep],
    [2, navigateStep],
    [1, unmountStep],
    [1, staleStrokeStep],
    [1, staleCardStep]
];
