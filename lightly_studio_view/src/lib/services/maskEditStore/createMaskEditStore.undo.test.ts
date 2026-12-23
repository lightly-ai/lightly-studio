import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useReversibleActions } from '#lib/hooks/index.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import type { StrokeOutcome } from './createMaskEditStore';
import { createTestStore, maskFromBits, segmentation } from './tests/maskEditStore.testHelpers';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const { reversibleActions, redoableActions, undo, redo, clearReversibleActions } =
    useReversibleActions();

/** Runs the undo callback of the newest entry directly, without the history bookkeeping. */
const undoNewest = () => Promise.resolve(get(reversibleActions)[0].execute());

function appliedId(outcome: StrokeOutcome): string {
    if (outcome.kind !== 'applied')
        throw new Error(`Expected an applied stroke, got ${outcome.kind}`);
    return outcome.annotationId;
}

function trackSettled(promise: Promise<unknown>) {
    const tracker = { isSettled: false };
    void promise.then(() => {
        tracker.isSettled = true;
    });
    return tracker;
}

describe('createMaskEditStore undo', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        clearReversibleActions();
    });

    it('adds the undo entry when the stroke ends, before its save', () => {
        const { store, api, brush, eraser, newStroke } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0001')
        ]);

        store.stroke(brush('a', '0100'));
        store.stroke(newStroke('0010', 'cat'));
        store.stroke(eraser('b', '0001'));

        expect(api.calls.filter((call) => call.isSettled)).toEqual([]);
        expect(get(reversibleActions)).toMatchObject([
            { description: 'Delete annotation', groupId: 'mask-edit', redo: expect.any(Function) },
            { description: 'Create annotation', groupId: 'mask-edit', redo: undefined },
            { description: 'Edit annotation', groupId: 'mask-edit', redo: undefined }
        ]);
    });

    it('clears redo when it accepts a stroke', async () => {
        const { store, api, brush, eraser } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0001')
        ]);
        store.stroke(eraser('a', '1000'));
        await api.respond();
        const undoing = undo();
        await api.respond(segmentation('a2', '1000'));
        await undoing;
        expect(get(redoableActions)).toHaveLength(1);

        store.stroke(brush('b', '0010'));

        expect(get(redoableActions)).toEqual([]);
    });

    it('undoes a stroke right after it, before its save', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));

        void undoNewest();

        expect(store.currentMask('a')).toEqual(maskFromBits('1000'));
        await api.respond();
        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1100' },
            { kind: 'update', id: 'a', bits: '1000', options: { fromHistory: true } }
        ]);
    });

    it('gives the pixel back to both annotations a stroke trimmed', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0110'),
            segmentation('c', '0011')
        ]);
        store.stroke(brush('a', '0010'));
        await api.respond();
        await api.respond();
        await api.respond();

        void undoNewest();
        await api.respond();
        await api.respond();

        expect(store.currentMask('b')).toEqual(maskFromBits('0110'));
        expect(store.currentMask('c')).toEqual(maskFromBits('0011'));
        expect(store.currentMask('a')).toEqual(maskFromBits('1000'));
        const restoredTrims = api.calls.slice(3, 5);
        expect(restoredTrims).toHaveLength(2);
        expect(restoredTrims).toEqual(
            expect.arrayContaining([
                expect.objectContaining({ kind: 'update', id: 'b', bits: '0110' }),
                expect.objectContaining({ kind: 'update', id: 'c', bits: '0011' })
            ])
        );
        expect(api.calls[5]).toMatchObject({ kind: 'update', id: 'a', bits: '1000' });
    });

    it('deletes the created annotation on undo, after the trims are restored', async () => {
        const { store, api, newStroke } = createTestStore([segmentation('a', '0011')]);
        const placeholderId = appliedId(store.stroke(newStroke('0110', 'cat')));
        await api.respond(segmentation('real', '0110'));
        await api.respond();

        void undoNewest();
        await api.respond();

        expect(store.currentMask('real')).toBeNull();
        expect(store.currentMask(placeholderId)).toBeNull();
        expect(api.calls).toMatchObject([
            { kind: 'create', bits: '0110' },
            { kind: 'update', id: 'a', bits: '0001' },
            { kind: 'update', id: 'a', bits: '0011' },
            { kind: 'remove', id: 'real' }
        ]);
    });

    it('deletes a created annotation on undo before its create is sent', async () => {
        const { store, api, brush, newStroke } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        store.stroke(newStroke('0010', 'cat'));

        void undoNewest();
        await api.respond();
        await api.respond(segmentation('real', '0010'));

        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1100' },
            { kind: 'create', bits: '0010' },
            { kind: 'remove', id: 'real' }
        ]);
    });

    it('deletes a created annotation on undo while its create is in flight', async () => {
        const { store, api, newStroke } = createTestStore();
        store.stroke(newStroke('0110', 'cat'));
        expect(api.calls).toMatchObject([{ kind: 'create', bits: '0110' }]);

        void undoNewest();
        await api.respond(segmentation('real', '0110'));

        expect(api.calls).toMatchObject([
            { kind: 'create', bits: '0110' },
            { kind: 'remove', id: 'real' }
        ]);
    });

    it('keeps the kind of a queued undo request when a later stroke deletes the annotation', async () => {
        const { store, api, brush, eraser } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        void undoNewest();

        store.stroke(eraser('a', '1000'));
        await api.respond();
        await api.respond();
        await api.respond();

        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1100' },
            { kind: 'update', id: 'a', bits: '1000' },
            { kind: 'remove', id: 'a' }
        ]);
    });

    it('re-creates an annotation the eraser deleted, and redo deletes it again', async () => {
        const cached = segmentation('a', '1100');
        const { store, api, eraser } = createTestStore([cached]);
        store.stroke(eraser('a', '1100'));
        await api.respond();

        const undoing = undo();
        await api.respond(segmentation('a2', '1100'));
        await undoing;
        expect(store.currentMask('a2')).toEqual(maskFromBits('1100'));
        expect(annotationIds.resolve('a')).toBe('a2');
        // The cache keeps 'a' until a load; the mark hides it in the view.
        expect(get(store.edits).get('a')).toEqual({
            kind: 'deleted',
            origin: { kind: 'existing', annotation: cached }
        });

        const redoing = redo();
        await api.respond();
        await redoing;

        expect(store.currentMask('a2')).toBeNull();
        expect(api.calls).toMatchObject([
            { kind: 'remove', id: 'a' },
            {
                kind: 'create',
                bits: '1100',
                origin: { kind: 'existing', annotation: cached },
                options: { fromHistory: true }
            },
            { kind: 'remove', id: 'a2', options: { fromHistory: true } }
        ]);
    });

    it('hides the cached mask of an annotation that an undo re-created', async () => {
        const { store, api, brush, eraser } = createTestStore([
            segmentation('a', '1100'),
            segmentation('b', '0001')
        ]);
        store.stroke(brush('a', '0010'));
        store.stroke(eraser('a', '1110'));
        await api.respond();
        await api.respond();
        const undoing = undoNewest();
        await api.respond(segmentation('a2', '1110'));
        await undoing;

        store.stroke(brush('b', '0100'));
        await api.respond();
        await api.respond();

        expect(store.currentMask('a')).toBeNull();
        expect(api.calls.slice(3)).toMatchObject([
            { kind: 'update', id: 'b', bits: '0101' },
            { kind: 'update', id: 'a2', bits: '1010' }
        ]);
        expect(api.calls).toHaveLength(5);
    });

    it('keys a re-created annotation by its new ID when the eraser deleted it before its create returned', async () => {
        const { store, api, onCreated, newStroke, eraser } = createTestStore();
        const placeholderId = appliedId(store.stroke(newStroke('1100', 'cat')));
        store.stroke(eraser(placeholderId, '1100'));

        void undoNewest();
        await api.respond(segmentation('real', '1100'));
        await api.respond();
        await api.respond(segmentation('real2', '1100'));

        expect(api.calls).toMatchObject([
            { kind: 'create', bits: '1100' },
            { kind: 'remove', id: 'real' },
            { kind: 'create', bits: '1100' }
        ]);
        const editKinds = [...get(store.edits)].map(([id, edit]) => [id, edit.kind]);
        expect(editKinds).toEqual([
            ['real2', 'mask'],
            ['real', 'deleted']
        ]);
        expect(store.currentMask('real2')).toEqual(maskFromBits('1100'));
        // The create returns while the undo shows the mask again, so it still moves the selection
        // to 'real', which the ID maps then lead to 'real2'.
        expect(onCreated).toHaveBeenCalledWith(
            placeholderId,
            expect.objectContaining({ sample_id: 'real' })
        );
        expect(annotationIds.resolve('real')).toBe('real2');
    });

    it('orders an undo safely when the target has no known mask', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));
        await api.respond();
        await api.respond();
        // A card undo re-created the target; neither the store nor the cache has its mask.
        annotationIds.replace('a', 'a2');

        void undoNewest();
        await api.respond();

        expect(api.calls.slice(2)).toMatchObject([
            { kind: 'update', id: 'b', bits: '0011' },
            { kind: 'update', id: 'a2', bits: '1000' }
        ]);
    });

    it('updates a trimmed annotation that the cache no longer has, and fails when it is gone', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));
        await api.respond();
        await api.respond();
        // A card undo re-created b as b2, which neither the cache nor the edits have.
        annotationIds.replace('b', 'b2');

        const undoing = undoNewest();
        const rejection = expect(undoing).rejects.toThrow('annotation not found');
        await api.fail(new Error('annotation not found'));

        await rejection;
        expect(toast.error).not.toHaveBeenCalled();
        expect(api.calls.slice(2)).toMatchObject([{ kind: 'update', id: 'b2', bits: '0011' }]);
        expect(api.calls).toHaveLength(3);
    });

    it('ignores locks on undo', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0010'));
        store.stroke({ ...brush('a', '0101'), lockedIds: new Set(['b']) });
        expect(store.currentMask('a')).toEqual(maskFromBits('1110'));
        expect(store.currentMask('b')).toEqual(maskFromBits('0001'));

        void undoNewest();
        void get(reversibleActions)[1].execute();
        // The strokes send 3 updates, the undos 3 more.
        const requestCount = 6;
        for (let index = 0; index < requestCount; index++) await api.respond();

        expect(store.currentMask('b')).toEqual(maskFromBits('0011'));
        expect(api.calls.at(-2)).toMatchObject({ kind: 'update', id: 'b', bits: '0011' });
    });

    it('resolves the undo callback when its requests finish', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));
        await api.respond();
        await api.respond();

        const undoing = trackSettled(undoNewest());
        await api.respond();
        expect(undoing.isSettled).toBe(false);
        await api.respond();

        expect(undoing.isSettled).toBe(true);
    });
});
