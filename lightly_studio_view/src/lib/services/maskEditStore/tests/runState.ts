import { get } from 'svelte/store';
import {
    createMaskEditStore,
    type MaskEditStore,
    type OpenStroke,
    type StrokeStart
} from '../createMaskEditStore';
import { isPlaceholderId } from '../pendingCreates';
import type { MaskEditApi } from '../types';
import {
    bitsOf,
    createFakeServer,
    createLoadingCache,
    setIndices,
    type CallResult,
    type FakeServer,
    type LoadingCache,
    type ServerClient,
    type StoredAnnotation
} from './fakeServer';
import { PARENT_SAMPLE_ID } from './helpers';
import { createRandom, pick, randomInt, randomPixels, type Random } from './random';

const WIDTHS = [4, 8];
const MIN_STEPS = 30;
const MAX_STEPS = 50;
const ANNOTATION_IDS = ['a', 'b', 'c'];
const MIN_ANNOTATIONS = 2;
const PIXEL_PROBABILITY = 0.4;
export const LABELS = ['cat', 'dog'];

export interface StoreRecord extends ServerClient {
    store: MaskEditStore;
    api: MaskEditApi;
    isDestroyed: boolean;
    /** True once a load landed after the store was created. */
    hasLoaded: boolean;
}

/** A stroke that has begun on a store and ends in a later step. */
export interface PendingStroke {
    record: StoreRecord;
    start: StrokeStart;
}

/** The stroke of an undo entry: its store, its target and its pixels. */
export interface EntryStroke {
    record: StoreRecord;
    /** The ID when the stroke ran; a placeholder for a create. */
    targetId: string;
    strokePixels: number[];
}

export interface TrackedPromise {
    label: string;
    isSettled: boolean;
}

/** The state of one random run: the fake server and cache, the stores, and what the
 *  invariants need. */
export interface RunState {
    random: Random;
    width: number;
    stepCount: number;
    server: FakeServer;
    loadingCache: LoadingCache;
    records: StoreRecord[];
    /** The newest store; destroyed while a new one waits for it to become idle. */
    current: StoreRecord;
    isNewStorePending: boolean;
    openStrokes: (PendingStroke & { open: OpenStroke })[];
    drags: PendingStroke[];
    tracked: TrackedPromise[];
    /** Outcomes that contradict the spec, found while the run steps. */
    violations: string[];
    /** Card requests that a closed store refused but still sent. */
    lateCardSends: string[];
    entryStrokes: Map<string, EntryStroke>;
    /** Each pixel that a remove covered since the last reset of the pixel history. */
    removedPixels: Set<number>;
    isHistoryStepRunning: boolean;
    /** A request of the current store failed, and no load has ended the failure yet. */
    isFailedSinceLoad: boolean;
    trace: string[];
}

export function createRunState(seed: number): RunState {
    const random = createRandom(seed);
    const width = pick(random, WIDTHS);
    const stepCount = randomInt(random, MIN_STEPS, MAX_STEPS);
    const server = createFakeServer(width, randomAnnotations(random, width));
    const storeSetup = { width, server, loadingCache: createLoadingCache(server), records: [] };
    const state: RunState = {
        ...storeSetup,
        random,
        stepCount,
        current: createStore(storeSetup),
        isNewStorePending: false,
        openStrokes: [],
        drags: [],
        tracked: [],
        violations: [],
        lateCardSends: [],
        entryStrokes: new Map(),
        removedPixels: new Set(),
        isHistoryStepRunning: false,
        isFailedSinceLoad: false,
        trace: [`width ${width}, server ${JSON.stringify(server.masks())}`]
    };
    state.loadingCache.cache.onLoaded(() => {
        if (state.current.isDestroyed) return;
        state.current.hasLoaded = true;
        state.isFailedSinceLoad = false;
    });
    return state;
}

/** A new store on the run's server and cache. It becomes the current store. */
export function mountStore(state: RunState): void {
    state.current = createStore(state);
    state.isFailedSinceLoad = false;
}

/** Mounts the new store once the closed one is idle, since only one store exists at a time. */
export function mountPendingStore(state: RunState): void {
    if (!state.isNewStorePending || get(state.current.store.isBusy)) return;
    mountStore(state);
    state.isNewStorePending = false;
    state.trace.push(`mount store ${state.current.storeIndex}`);
}

export function destroyCurrent(state: RunState): void {
    state.current.store.destroy();
    state.current.isDestroyed = true;
}

export function track(state: RunState, label: string, promise: Promise<unknown>): void {
    const entry = { label, isSettled: false };
    state.tracked.push(entry);
    const markSettled = () => {
        entry.isSettled = true;
    };
    promise.then(markSettled, markSettled);
}

export function addRemovedPixels(state: RunState, indices: number[]): void {
    for (const index of indices) state.removedPixels.add(index);
}

export function noteCallResult(state: RunState, { storeIndex, isFailed }: CallResult): void {
    if (isFailed && storeIndex === state.current.storeIndex) state.isFailedSinceLoad = true;
}

/** Each annotation that the cache or the store's edits have. */
export function knownIds(state: RunState, store: MaskEditStore): string[] {
    const cachedIds = state.loadingCache.cache.annotations().map(({ sample_id }) => sample_id);
    return [...new Set([...cachedIds, ...get(store.edits).keys()])];
}

export function visibleIds(state: RunState, store: MaskEditStore): string[] {
    return knownIds(state, store).filter((id) => store.currentMask(id) !== null);
}

/** A card shows each annotation with a mask once the server has given it an ID. */
export function cardIds(state: RunState, store: MaskEditStore): string[] {
    return visibleIds(state, store).filter((id) => !isPlaceholderId(id));
}

/** Each pixel that some annotation holds, as the store shows it. */
export function shownPixels(state: RunState, store: MaskEditStore): Set<number> {
    const ids = visibleIds(state, store);
    return new Set(ids.flatMap((id) => setIndices(bitsOf(store.currentMask(id)))));
}

export function randomMask(state: RunState) {
    return randomPixels(state.random, state.width, PIXEL_PROBABILITY);
}

/** What a new store needs from the run. */
type StoreSetup = Pick<RunState, 'width' | 'server' | 'loadingCache' | 'records'>;

function createStore(state: StoreSetup): StoreRecord {
    const record = { storeIndex: state.records.length, isDestroyed: false, hasLoaded: false };
    const isDrained = () => record.isDestroyed && !get(store.isBusy);
    const api = state.server.apiFor({ storeIndex: record.storeIndex, isDrained });
    const store = createMaskEditStore({
        size: { width: state.width, height: 1 },
        parentSampleId: PARENT_SAMPLE_ID,
        api,
        cache: state.loadingCache.cache,
        onCreated: () => {}
    });
    const storeRecord = Object.assign(record, { store, api, isDrained });
    state.records.push(storeRecord);
    return storeRecord;
}

/** Two or three annotations, each with at least one pixel. */
function randomAnnotations(random: Random, width: number): Map<string, StoredAnnotation> {
    const count = randomInt(random, MIN_ANNOTATIONS, ANNOTATION_IDS.length);
    return new Map(
        ANNOTATION_IDS.slice(0, count).map((id) => {
            const pixels = randomPixels(random, width, PIXEL_PROBABILITY);
            pixels[randomInt(random, 0, width - 1)] = 1;
            return [id, { bits: bitsOf(pixels), labelName: pick(random, LABELS) }];
        })
    );
}
