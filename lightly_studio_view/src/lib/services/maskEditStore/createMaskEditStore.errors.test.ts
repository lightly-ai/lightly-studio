import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AnnotationClassNotAvailableError, useReversibleActions } from '#lib/hooks/index.ts';
import {
    createTestStore,
    flushPromises,
    maskFromBits,
    segmentation
} from './tests/maskEditStore.testHelpers';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const { reversibleActions, undo, clearReversibleActions } = useReversibleActions();

const SAVE_FAILED_MESSAGE = 'Failed to save the segmentation mask. Please try again.';

const entryIds = () => get(reversibleActions).map((entry) => entry.id);

describe('createMaskEditStore errors', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        clearReversibleActions();
    });

    it('on a failure drops what is not sent, reloads and shows one toast', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0110')
        ]);
        store.stroke(brush('a', '0100'));
        store.stroke(brush('b', '1000'));
        const reloadsBefore = cache.reloads;

        await api.fail(new Error('server error'));

        expect(api.calls).toHaveLength(1);
        expect(get(store.isBusy)).toBe(false);
        expect(cache.reloads).toBe(reloadsBefore + 1);
        expect(toast.error).toHaveBeenCalledOnce();
        expect(toast.error).toHaveBeenCalledWith(SAVE_FAILED_MESSAGE);
    });

    it('drops the undo entries of the strokes after the failed one and keeps older ones', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        store.stroke(brush('a', '0010'));
        store.stroke(brush('a', '0001'));
        const [, failedEntryId, olderEntryId] = entryIds();

        await api.fail(new Error('server error'));

        expect(entryIds()).toEqual([failedEntryId, olderEntryId]);
    });

    it('keeps the entry of the failed stroke', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0110')
        ]);
        store.stroke(brush('a', '0100'));
        const strokeEntryIds = entryIds();

        await api.fail(new Error('server error'));

        expect(api.calls).toHaveLength(1);
        expect(entryIds()).toEqual(strokeEntryIds);
    });

    it('undo after the reload restores every mask from before a stroke whose trim failed after its target was saved', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0110')
        ]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        await api.fail(new Error('server error'));
        cache.annotations = [segmentation('a', '1100'), segmentation('b', '0110')];
        cache.emitLoaded();

        const undoing = undo();
        await api.respond();
        await api.respond();
        await undoing;

        expect(store.currentMask('a')).toEqual(maskFromBits('1000'));
        expect(store.currentMask('b')).toEqual(maskFromBits('0110'));
        expect(api.calls.slice(2)).toMatchObject([
            { kind: 'update', id: 'b', bits: '0110' },
            { kind: 'update', id: 'a', bits: '1000' }
        ]);
    });

    it('undo removes the pixels of a request that the server committed but the browser saw fail', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.fail(new Error('proxy timeout'));
        cache.annotations = [segmentation('a', '1100')];
        cache.emitLoaded();

        const undoing = undo();
        await api.respond();
        await undoing;

        expect(store.currentMask('a')).toEqual(maskFromBits('1000'));
        expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'a', bits: '1000' });
    });

    it('undo of a create that failed restores only the trimmed annotations', async () => {
        const { store, api, cache, newStroke } = createTestStore([segmentation('a', '0011')]);
        store.stroke(newStroke('0110', 'cat'));
        await api.fail(new Error('server error'));
        cache.emitLoaded();

        const undoing = undo();
        await api.respond();
        await undoing;

        expect(api.calls).toMatchObject([
            { kind: 'create', bits: '0110' },
            { kind: 'update', id: 'a', bits: '0011' }
        ]);
        expect(api.calls).toHaveLength(2);
    });

    it('keeps the entry of an undo whose request fails, and shows no store toast', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.respond();
        const strokeEntryIds = entryIds();

        const undoing = undo();
        const rejection = expect(undoing).rejects.toThrow('server error');
        await api.fail(new Error('server error'));

        await rejection;
        expect(entryIds()).toEqual(strokeEntryIds);
        expect(toast.error).not.toHaveBeenCalled();
    });

    it('refuses strokes and undo between a failure and its reload', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.fail(new Error('server error'));
        const strokeEntryIds = entryIds();

        expect(store.stroke(brush('a', '0010'))).toEqual({ kind: 'refused' });
        await expect(undo()).rejects.toThrow('refuses undo and redo');

        expect(entryIds()).toEqual(strokeEntryIds);
        expect(api.calls).toHaveLength(1);
        cache.emitLoaded();
        expect(store.stroke(brush('a', '0010'))).toEqual({ kind: 'applied', annotationId: 'a' });
    });

    it('reloads on a refused stroke after the recovery reload failed', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.fail(new Error('server error'));
        const reloadsAfterFailure = cache.reloads;

        expect(store.stroke(brush('a', '0010'))).toEqual({ kind: 'refused' });

        expect(cache.reloads).toBe(reloadsAfterFailure + 1);
    });

    it('reloads on a refused undo after the recovery reload failed', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.fail(new Error('server error'));
        const reloadsAfterFailure = cache.reloads;

        await expect(undo()).rejects.toThrow('refuses undo and redo');

        expect(cache.reloads).toBe(reloadsAfterFailure + 1);
    });

    it('takes the failure path when an update finds no annotation, from a stroke or an undo, without a re-create', async () => {
        const { store, api, cache, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));
        await api.respond();
        await api.fail(new Error('annotation not found'));
        expect(toast.error).toHaveBeenCalledOnce();
        cache.annotations = [segmentation('a', '1110')];
        cache.emitLoaded();
        const reloadsBefore = cache.reloads;

        const undoing = undo();
        const rejection = expect(undoing).rejects.toThrow('annotation not found');
        await api.fail(new Error('annotation not found'));

        await rejection;
        expect(cache.reloads).toBe(reloadsBefore + 1);
        expect(toast.error).toHaveBeenCalledOnce();
        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1110' },
            { kind: 'update', id: 'b', bits: '0001' },
            { kind: 'update', id: 'b', bits: '0011' }
        ]);
        expect(api.calls).toHaveLength(3);
    });

    it('shows the message of AnnotationClassNotAvailableError and never sends the trims', async () => {
        const { store, api, newStroke } = createTestStore([segmentation('a', '0011')]);
        store.stroke(newStroke('0110', 'dog'));

        await api.fail(new AnnotationClassNotAvailableError('dog'));

        expect(toast.error).toHaveBeenCalledWith(
            'Class "dog" is no longer available. Choose another class.'
        );
        expect(api.calls).toHaveLength(1);
    });

    it('drops edits on the load that ends a failure', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        await api.fail(new Error('server error'));
        expect(get(store.edits).size).toBe(1);

        cache.emitLoaded();

        expect(get(store.edits).size).toBe(0);
        expect(store.currentMask('a')).toEqual(maskFromBits('1000'));
    });

    it('resolves whenIdle after a failure', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        store.stroke(brush('a', '0100'));
        store.stroke(brush('a', '0010'));
        let isIdle = false;
        void store.whenIdle().then(() => {
            isIdle = true;
        });

        await api.fail(new Error('server error'));
        await flushPromises();

        expect(isIdle).toBe(true);
    });

    it('updates instead of re-creating after an erase whose delete failed', async () => {
        const { store, api, cache, eraser } = createTestStore([segmentation('a', '1100')]);
        store.stroke(eraser('a', '1100'));
        await api.fail(new Error('server error'));
        cache.emitLoaded();

        const undoing = undo();
        await api.respond();
        await undoing;

        expect(api.calls).toMatchObject([
            { kind: 'remove', id: 'a' },
            { kind: 'update', id: 'a', bits: '1100' }
        ]);
        expect(api.calls).toHaveLength(2);
    });
});
