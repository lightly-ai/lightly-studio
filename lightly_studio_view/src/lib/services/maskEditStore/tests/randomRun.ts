import { get } from 'svelte/store';
import { bitsOf, setIndices } from './fakeServer';
import { weightedPick } from './random';
import { STEPS } from './randomSteps';
import { createRunState, knownIds, mountPendingStore, noteCallResult, track } from './runState';

/**
 * Random orders of strokes, undo and redo, card requests, server answers, loads and store
 * changes on one fake server, and the queries that check the invariants of the store.
 */
export function createRandomRun(seed: number) {
    const state = createRunState(seed);
    const { server } = state;

    /** Runs one random step that can run now. */
    async function step(): Promise<void> {
        let line: string | null = null;
        while (line === null) line = weightedPick(state.random, STEPS)(state);
        state.trace.push(line);
        await settle();
        mountPendingStore(state);
    }

    /** Ends the run as the user stops: the tools close their open strokes, and the server
     *  answers every call. */
    async function finish(): Promise<void> {
        for (const { open } of state.openStrokes) open.close();
        state.openStrokes = [];
        state.drags = [];
        while (server.hasOpenCall()) {
            noteCallResult(state, server.respondOldest());
            await settle();
        }
        mountPendingStore(state);
        const { current } = state;
        track(state, `final whenIdle of store ${current.storeIndex}`, current.store.whenIdle());
        await settle();
    }

    /** The current store's edits as bits; null for a deleted annotation. */
    function editedMasks(): Record<string, string | null> {
        const edits = [...get(state.current.store.edits)];
        return Object.fromEntries(
            edits.map(([id, edit]) => [id, edit.kind === 'mask' ? bitsOf(edit.pixels) : null])
        );
    }

    function serverMasksOf(ids: string[]): Record<string, string | null> {
        const masks = server.masks();
        return Object.fromEntries(ids.map((id) => [id, masks[id] ?? null]));
    }

    /** The current mask of each annotation that has one, as the current store shows it. */
    function currentMasks(): Record<string, string> {
        const { store } = state.current;
        const ids = new Set([...knownIds(state, store), ...Object.keys(server.masks())]);
        return Object.fromEntries(
            [...ids].flatMap((id) => {
                const mask = store.currentMask(id);
                return mask === null ? [] : [[id, bitsOf(mask)]];
            })
        );
    }

    /** Each pixel that an annotation held since the last reset, that no remove covered and
     *  that no annotation holds now. */
    function lostPixels(): number[] {
        const held = new Set(Object.values(server.masks()).flatMap(setIndices));
        return [...server.heldPixels()].filter(
            (index) => !state.removedPixels.has(index) && !held.has(index)
        );
    }

    /** Call it only while the run is quiet: every remove recorded so far has been sent. */
    function resetPixelHistory(): void {
        server.resetHeldPixels();
        state.removedPixels = new Set();
    }

    /** Each call that a closed store sent after it became idle, and each refused card request
     *  that was sent. */
    function callsQueuedAfterDestroy(): string[] {
        const lateCalls = server.calls.filter(({ isAfterDrain }) => isAfterDrain);
        return [
            ...lateCalls.map(({ storeIndex, kind, id }) => `store ${storeIndex}: ${kind} ${id}`),
            ...state.lateCardSends
        ];
    }

    return {
        trace: state.trace,
        violations: state.violations,
        stepCount: state.stepCount,
        step,
        finish,
        store: () => state.current.store,
        /** True when no request is in flight in any store. */
        isQuiet: () => !server.hasOpenCall(),
        /** Rule 1 holds unless a request failed and no load has ended the failure yet. */
        isRuleOneApplicable: () => !state.isFailedSinceLoad,
        unsettled: () =>
            state.tracked.filter(({ isSettled }) => !isSettled).map(({ label }) => label),
        editedMasks,
        serverMasksOf,
        currentMasks,
        serverMasks: () => server.masks(),
        lostPixels,
        resetPixelHistory,
        callsQueuedAfterDestroy,
        emitServerLoad: () => state.loadingCache.emitServerLoad()
    };
}

/** Waits until every promise chain that is ready has run. */
function settle(): Promise<void> {
    return new Promise((resolve) => setImmediate(resolve));
}
