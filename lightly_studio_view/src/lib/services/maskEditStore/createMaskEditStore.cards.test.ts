import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { encodeBinaryMaskToRLE } from '#lib/components/SampleAnnotation/utils.ts';
import { useReversibleActions } from '#lib/hooks/index.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import {
    createTestStore,
    createUnloadedTestStore,
    flushPromises,
    maskFromBits,
    segmentation
} from './tests/maskEditStore.testHelpers';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const { reversibleActions, redoableActions, undo, redo, clearReversibleActions } =
    useReversibleActions();

type FakeApi = ReturnType<typeof createTestStore>['api'];

/** A card request that deletes `annotationId` through the fake API, so it shows in `api.calls`.
 *  It resolves the ID when it is sent, as the cards do. */
const cardDelete = (api: FakeApi, annotationId: string) => ({
    send: () => api.api.remove(annotationIds.resolve(annotationId), 'segmentation_mask', {}),
    deletes: annotationId
});

describe('createMaskEditStore card requests', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        clearReversibleActions();
    });

    it('sends a card delete after the requests queued before it', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0110')
        ]);
        store.stroke(brush('a', '0100'));

        const [deletion] = store.queueRequests([cardDelete(api, 'b')]);
        await api.respond();
        await api.respond();
        await api.respond();

        await expect(deletion).resolves.toBeUndefined();
        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1100' },
            { kind: 'update', id: 'b', bits: '0010' },
            { kind: 'remove', id: 'b' }
        ]);
    });

    it('marks a card delete of an annotation that the store does not know yet', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        // A card undo re-created a2, which neither the edits nor the cache has yet.
        const [deletion] = store.queueRequests([cardDelete(api, 'a2')]);
        cache.annotations = [segmentation('a', '1000'), segmentation('a2', '0110')];
        cache.emitLoaded();

        expect(store.currentMask('a2')).toBeNull();
        store.stroke(brush('a', '0100'));
        await api.respond();
        await api.respond();

        await expect(deletion).resolves.toBeUndefined();
        expect(api.calls).toMatchObject([
            { kind: 'remove', id: 'a2' },
            { kind: 'update', id: 'a', bits: '1100' }
        ]);
        expect(api.calls).toHaveLength(2);
    });

    it('hides the new ID of an annotation that a card undo queued before the delete re-created', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1100'),
            segmentation('b', '0001')
        ]);
        let finishRecreate = () => {};
        // The card undo re-creates a as a2.
        void store.queueRequests([
            { send: () => new Promise<void>((resolve) => (finishRecreate = resolve)) }
        ]);
        const [deletion] = store.queueRequests([cardDelete(api, 'a')]);
        annotationIds.replace('a', 'a2');
        cache.annotations = [segmentation('a2', '1100'), segmentation('b', '0001')];
        cache.emitLoaded();

        expect(store.currentMask('a2')).toBeNull();
        store.stroke(brush('b', '0100'));
        finishRecreate();
        await flushPromises();
        await api.respond();
        await api.respond();

        await expect(deletion).resolves.toBeUndefined();
        expect(store.currentMask('a2')).toBeNull();
        expect(api.calls).toMatchObject([
            { kind: 'remove', id: 'a2' },
            { kind: 'update', id: 'b', bits: '0101' }
        ]);
        expect(api.calls).toHaveLength(2);
    });

    it('hides the new ID until the redo of a card delete is sent', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1100'),
            segmentation('b', '0001')
        ]);
        let finishRecreate = () => {};
        // Keeps the card requests queued, so both deletes of a wait unsent.
        store.stroke(brush('b', '0010'));
        void store.queueRequests([cardDelete(api, 'a')]);
        // The card undo re-creates a as a2, and the card redo deletes it again.
        void store.queueRequests([
            { send: () => new Promise<void>((resolve) => (finishRecreate = resolve)) }
        ]);
        void store.queueRequests([cardDelete(api, 'a')]);
        await api.respond();
        await api.respond();
        annotationIds.replace('a', 'a2');
        cache.annotations = [segmentation('a2', '1100'), segmentation('b', '0011')];
        cache.emitLoaded();

        expect(store.currentMask('a2')).toBeNull();
        finishRecreate();
        await flushPromises();
        await api.respond();
        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'b', bits: '0011' },
            { kind: 'remove', id: 'a' },
            { kind: 'remove', id: 'a2' }
        ]);
    });

    it('still drops the edits after an empty card action', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();

        expect(store.queueRequests([])).toEqual([]);
        cache.annotations = [segmentation('a', '1100')];
        cache.emitLoaded();

        expect(get(store.edits).size).toBe(0);
    });

    it('neither trims nor updates an annotation with a queued card delete', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0110')
        ]);

        void store.queueRequests([cardDelete(api, 'b')]);
        store.stroke(brush('a', '0110'));

        expect(store.stroke(brush('b', '0001'))).toEqual({ kind: 'none' });
        expect(store.currentMask('b')).toBeNull();
        await api.respond();
        await api.respond();
        expect(api.calls).toMatchObject([
            { kind: 'remove', id: 'b' },
            { kind: 'update', id: 'a', bits: '1110' }
        ]);
        expect(api.calls).toHaveLength(2);
    });

    it('keeps one mask per annotation when a stroke is undone after a card delete and its undo', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1100'),
            segmentation('b', '0001')
        ]);
        store.stroke(brush('a', '0010'));
        await api.respond();
        void store.queueRequests([cardDelete(api, 'a')]);
        await api.respond();
        // The card undo re-creates the annotation as a2.
        void store.queueRequests([{ send: () => Promise.resolve() }]);
        await flushPromises();
        annotationIds.replace('a', 'a2');

        const undoing = undo();
        await api.respond();
        await undoing;
        expect(get(store.edits).get('a')?.kind).toBe('deleted');
        expect(store.currentMask('a2')).toEqual(maskFromBits('1100'));

        store.stroke(brush('b', '0100'));
        await api.respond();
        await api.respond();
        const strokeCalls = api.calls.slice(3);
        expect(strokeCalls).toMatchObject([
            { kind: 'update', id: 'b', bits: '0101' },
            { kind: 'update', id: 'a2', bits: '1000' }
        ]);
        expect(strokeCalls).toHaveLength(2);
    });

    it('refuses the undo of a stroke on an annotation with a queued card delete, and sends nothing', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0001')
        ]);
        // The stroke's update keeps the card delete queued.
        store.stroke(brush('a', '0100'));
        void store.queueRequests([cardDelete(api, 'a')]);

        await expect(undo()).rejects.toThrow('A card deletes');
        store.stroke(brush('b', '0010'));
        await api.respond();
        await api.respond();
        await api.respond();

        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1100' },
            { kind: 'remove', id: 'a' },
            { kind: 'update', id: 'b', bits: '0011' }
        ]);
        expect(api.calls).toHaveLength(3);
        expect(get(reversibleActions)).toHaveLength(2);
    });

    it('refuses the undo of a stroke on an annotation whose card delete is sent', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        void store.queueRequests([cardDelete(api, 'a')]);

        await expect(undo()).rejects.toThrow('A card deletes');
        await api.respond();

        expect(api.calls.slice(1)).toMatchObject([{ kind: 'remove', id: 'a' }]);
        expect(api.calls).toHaveLength(2);
        expect(get(reversibleActions)).toHaveLength(1);
    });

    it('refuses the redo of an erase whose re-created annotation a card deletes', async () => {
        const { store, api, eraser } = createTestStore([segmentation('a', '1000')]);
        store.stroke(eraser('a', '1000'));
        await api.respond();
        const undoing = undo();
        await api.respond(segmentation('a2', '1000'));
        await undoing;
        void store.queueRequests([cardDelete(api, 'a2')]);

        await expect(redo()).rejects.toThrow('A card deletes');
        await api.respond();

        expect(api.calls.slice(2)).toMatchObject([{ kind: 'remove', id: 'a2' }]);
        expect(api.calls).toHaveLength(3);
        expect(get(redoableActions)).toHaveLength(1);
    });

    it('queues the requests of a move in one step and drops the delete when the copy fails', async () => {
        const { store, api } = createTestStore([segmentation('a', '1000')]);
        const copyMask = { rle: encodeBinaryMaskToRLE(maskFromBits('1000')), boundingBox: null };
        const deleteOriginal = vi.fn(() => Promise.resolve());

        const [copy, deletion] = store.queueRequests([
            {
                send: () =>
                    api.api.create(
                        {
                            kind: 'new',
                            parentSampleId: 'sample',
                            labelName: 'dog',
                            annotationSource: null
                        },
                        copyMask,
                        {}
                    )
            },
            { send: deleteOriginal, deletes: 'a' }
        ]);
        const copyRejection = expect(copy).rejects.toThrow('copy failed');
        const deleteRejection = expect(deletion).rejects.toThrow('copy failed');
        expect(store.currentMask('a')).toBeNull();
        await api.fail(new Error('copy failed'));

        await copyRejection;
        await deleteRejection;
        expect(deleteOriginal).not.toHaveBeenCalled();
        expect(toast.error).not.toHaveBeenCalled();
    });

    it('takes the failure path without its toast when a card delete fails', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0001')
        ]);
        const [deletion] = store.queueRequests([cardDelete(api, 'b')]);
        const rejection = expect(deletion).rejects.toThrow('server error');
        store.stroke(brush('a', '0100'));
        const reloadsBefore = cache.reloads;

        await api.fail(new Error('server error'));

        await rejection;
        expect(api.calls).toHaveLength(1);
        expect(cache.reloads).toBe(reloadsBefore + 1);
        expect(toast.error).not.toHaveBeenCalled();
        cache.emitLoaded();
        expect(store.currentMask('b')).toEqual(maskFromBits('0001'));
    });

    it('rejects a card delete queued behind a failing update', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0001')
        ]);
        store.stroke(brush('a', '0100'));
        const sendDelete = vi.fn(() => Promise.resolve());
        const [deletion] = store.queueRequests([{ send: sendDelete, deletes: 'b' }]);
        const rejection = expect(deletion).rejects.toThrow('server error');

        await api.fail(new Error('server error'));

        await rejection;
        expect(sendDelete).not.toHaveBeenCalled();
    });

    it('refuses card requests and card undo between a failure and its reload', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.fail(new Error('server error'));
        const send = vi.fn(() => Promise.resolve());

        // A card undo is one more `queueRequests` call.
        const [deletion, cardUndo] = store.queueRequests([{ send, deletes: 'a' }, { send }]);

        await expect(deletion).rejects.toThrow('refuses card requests');
        await expect(cardUndo).rejects.toThrow('refuses card requests');
        expect(send).not.toHaveBeenCalled();
        expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
    });

    it('accepts card requests before the first load', async () => {
        const { store } = createUnloadedTestStore();
        const send = vi.fn(() => Promise.resolve('sent'));

        const [request] = store.queueRequests([{ send }]);

        await expect(request).resolves.toBe('sent');
        expect(send).toHaveBeenCalledOnce();
    });

    it('keeps the deleted mark until the cache has caught up', async () => {
        const { store, api, cache } = createTestStore([segmentation('a', '1000')]);
        void store.queueRequests([cardDelete(api, 'a')]);

        cache.emitLoaded();
        expect(store.currentMask('a')).toBeNull();
        await api.respond();
        expect(store.currentMask('a')).toBeNull();

        cache.annotations = [];
        cache.emitLoaded();
        expect(get(store.edits).size).toBe(0);
        expect(store.currentMask('a')).toBeNull();
    });

    it('reloads on a refused card request after the recovery reload failed', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.fail(new Error('server error'));
        const reloadsAfterFailure = cache.reloads;

        const [request] = store.queueRequests([{ send: () => Promise.resolve() }]);

        await expect(request).rejects.toThrow('refuses card requests');
        expect(cache.reloads).toBe(reloadsAfterFailure + 1);
    });

    it('drops the mark of a card delete on the load that ends a failure', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0001')
        ]);
        void store.queueRequests([cardDelete(api, 'b')]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        await api.fail(new Error('server error'));
        expect(get(store.edits).get('b')?.kind).toBe('deleted');

        cache.annotations = [segmentation('a', '1000')];
        cache.emitLoaded();

        expect(get(store.edits).size).toBe(0);
    });

    it('shows the subscribers of the edits the mask of an annotation whose unsent card delete a failure dropped', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0001')
        ]);
        store.stroke(brush('a', '0100'));
        const [deletion] = store.queueRequests([cardDelete(api, 'b')]);
        const rejection = expect(deletion).rejects.toThrow('server error');
        await api.fail(new Error('server error'));
        await rejection;
        const masksOfB: (Uint8Array | null)[] = [];
        const unsubscribe = store.edits.subscribe(() => masksOfB.push(store.currentMask('b')));

        cache.emitLoaded();
        unsubscribe();

        expect(masksOfB.at(-1)).toEqual(maskFromBits('0001'));
    });

    it('is destroyed and rejects card requests at once after destroy', async () => {
        const { store } = createTestStore([segmentation('a', '1000')]);
        const send = vi.fn(() => Promise.resolve());
        expect(store.isDestroyed).toBe(false);
        store.destroy();

        const [request] = store.queueRequests([{ send, deletes: 'a' }]);

        await expect(request).rejects.toThrow('refuses card requests');
        expect(send).not.toHaveBeenCalled();
        expect(store.isDestroyed).toBe(true);
    });
});
