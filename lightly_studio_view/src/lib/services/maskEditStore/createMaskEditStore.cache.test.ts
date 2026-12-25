import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useReversibleActions } from '#lib/hooks/index.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import {
    createTestStore,
    createUnloadedTestStore,
    maskFromBits,
    segmentation
} from './tests/maskEditStore.testHelpers';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const { reversibleActions, clearReversibleActions } = useReversibleActions();

/** Runs the undo callback of the newest entry directly, without the history bookkeeping. */
const undoNewest = () => Promise.resolve(get(reversibleActions)[0].execute());

describe('createMaskEditStore cache', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        clearReversibleActions();
    });

    it('reloads when it is created and refuses strokes until that load succeeds', () => {
        const { store, api, cache, brush } = createUnloadedTestStore();
        expect(cache.reloads).toBe(1);
        cache.loading = true;

        expect(store.stroke(brush('a', '0100'))).toEqual({ kind: 'refused' });
        expect(api.calls).toEqual([]);

        cache.annotations = [segmentation('a', '1000')];
        cache.loading = false;
        cache.emitLoaded();

        expect(store.stroke(brush('a', '0100'))).toEqual({ kind: 'applied', annotationId: 'a' });
        expect(api.calls).toMatchObject([{ kind: 'update', id: 'a', bits: '1100' }]);
    });

    it('keeps refusing strokes when the first load fails, and reloads on a refused stroke', () => {
        const { store, api, cache, brush } = createUnloadedTestStore();
        cache.loading = false;

        expect(store.stroke(brush('a', '0100'))).toEqual({ kind: 'refused' });
        expect(cache.reloads).toBe(2);

        cache.loading = true;
        expect(store.stroke(brush('a', '0100'))).toEqual({ kind: 'refused' });
        expect(cache.reloads).toBe(2);
        expect(api.calls).toEqual([]);
    });

    it('reloads once when the request queue becomes empty', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));
        await api.respond();
        expect(cache.reloads).toBe(1);

        await api.respond();

        // The reload of the creation, and the one of the empty queue.
        expect(cache.reloads).toBe(2);
    });

    it('drops edits after the first successful load once the queue is empty', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();

        cache.annotations = [segmentation('a', '1100')];
        cache.emitLoaded();

        expect(get(store.edits).size).toBe(0);
        expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
    });

    it('shows the loaded masks in the step that drops edits', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        const seenMasks: (Uint8Array | null)[] = [];
        const unsubscribe = store.edits.subscribe(() => seenMasks.push(store.currentMask('a')));

        // Another tab added a pixel after the save.
        cache.annotations = [segmentation('a', '1110')];
        cache.emitLoaded();
        unsubscribe();

        expect(seenMasks).toEqual([maskFromBits('1100'), maskFromBits('1110')]);
    });

    it('also drops them after a load that another caller started', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        cache.annotations = [segmentation('a', '1100')];

        // A component refetch: the store did not start it, but it started after the queue emptied.
        cache.emitLoaded();

        expect(get(store.edits).size).toBe(0);
    });

    it('keeps edits when no load succeeds', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();

        expect([...get(store.edits).keys()]).toEqual(['a']);
        expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
    });

    it('keeps edits when a stroke is queued before the load, and reloads again', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        store.stroke(brush('a', '0010'));

        cache.annotations = [segmentation('a', '1100')];
        cache.emitLoaded();
        expect(store.currentMask('a')).toEqual(maskFromBits('1110'));
        await api.respond();
        expect(cache.reloads).toBe(3);
        expect(store.currentMask('a')).toEqual(maskFromBits('1110'));

        cache.annotations = [segmentation('a', '1110')];
        cache.emitLoaded();
        expect(get(store.edits).size).toBe(0);
    });

    it('ignores loads while requests are queued', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));

        // A load that started before the save lands while it is in flight.
        cache.emitLoaded();
        await api.respond();

        expect([...get(store.edits).keys()]).toEqual(['a']);
        expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
    });

    it('refuses strokes after destroy and still sends what is queued', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));

        store.destroy();

        expect(store.stroke(brush('a', '0001'))).toEqual({ kind: 'refused' });
        await expect(undoNewest()).rejects.toThrow('refuses undo and redo');
        await api.respond();
        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1110' },
            { kind: 'update', id: 'b', bits: '0001' }
        ]);
    });

    it('orders an undo by what its stroke did, also once the edits were dropped', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));
        await api.respond();
        await api.respond();
        cache.annotations = [segmentation('a', '1110'), segmentation('b', '0001')];
        cache.emitLoaded();
        expect(get(store.edits).size).toBe(0);
        // A card undo re-created the target; neither the store nor the cache has its mask, so
        // ordering by the current masks would send the target first.
        annotationIds.replace('a', 'a2');

        void undoNewest();
        await api.respond();

        expect(api.calls.slice(2)).toMatchObject([
            { kind: 'update', id: 'b', bits: '0011' },
            { kind: 'update', id: 'a2', bits: '1000' }
        ]);
    });
});
