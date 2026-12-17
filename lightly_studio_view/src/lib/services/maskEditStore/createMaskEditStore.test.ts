import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { createTestStore, flushPromises, maskFromBits, segmentation } from './tests/helpers';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const locked = (ids: string[]) => ({ lockedIds: new Set(ids) });

function trackIdle(whenIdle: Promise<void>) {
    const tracker = { isIdle: false };
    void whenIdle.then(() => {
        tracker.isIdle = true;
    });
    return tracker;
}

describe('createMaskEditStore', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('applies a stroke at once and sends the whole mask', () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);

        expect(store.stroke(brush('a', '0100'))).toEqual({ kind: 'applied', annotationId: 'a' });

        expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1100', options: { fromHistory: true } }
        ]);
    });

    it('sends the target before the trimmed annotations', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);

        store.stroke(brush('a', '0110'));
        expect(api.calls).toMatchObject([{ kind: 'update', id: 'a', bits: '1110' }]);

        await api.respond();
        expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'b', bits: '0001' });
    });

    it('builds the second of two quick strokes on the first, despite a late reload', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);

        store.stroke(brush('a', '0100'));
        cache.emitLoaded();
        store.stroke(brush('a', '0010'));
        await api.respond();

        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1100' },
            { kind: 'update', id: 'a', bits: '1110' }
        ]);
    });

    it('keeps the current mask when a reload that started before a save lands after it', async () => {
        const { store, api, cache, brush } = createTestStore([segmentation('a', '1000')]);

        store.stroke(brush('a', '0100'));
        await api.respond();
        cache.annotations = [segmentation('a', '1000')];
        cache.emitLoaded();

        expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
    });

    it('sends nothing for a stroke on an existing annotation that locks cover entirely', () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0100')
        ]);

        const outcome = store.stroke({ ...brush('a', '0100'), ...locked(['b']) });

        expect(outcome).toEqual({ kind: 'none' });
        expect(toast.error).not.toHaveBeenCalled();
        expect(api.calls).toEqual([]);
    });

    it('sends nothing and shows "Invalid segmentation mask" for a SLIC remove that empties the mask', () => {
        const { store, api, slic } = createTestStore([segmentation('a', '1100')]);

        expect(store.stroke(slic('a', 'remove', '1100'))).toEqual({ kind: 'invalid' });

        expect(toast.error).toHaveBeenCalledWith('Invalid segmentation mask');
        expect(store.currentMask('a')).toEqual(maskFromBits('1100'));
        expect(api.calls).toEqual([]);
    });

    it('erases a locked annotation with the eraser; a SLIC remove on it does nothing', () => {
        const { store, api, eraser, slic } = createTestStore([segmentation('a', '1110')]);

        const slicOutcome = store.stroke({ ...slic('a', 'remove', '0010'), ...locked(['a']) });
        const eraserOutcome = store.stroke({ ...eraser('a', '0100'), ...locked(['a']) });

        expect(slicOutcome).toEqual({ kind: 'none' });
        expect(eraserOutcome).toEqual({ kind: 'applied', annotationId: 'a' });
        expect(api.calls).toMatchObject([{ kind: 'update', id: 'a', bits: '1010' }]);
    });

    it('marks an annotation that the eraser empties as deleted and sends the delete', () => {
        const { store, api, eraser } = createTestStore([segmentation('a', '1100')]);

        expect(store.stroke(eraser('a', '1100'))).toEqual({ kind: 'deleted', annotationId: 'a' });

        expect(get(store.edits).get('a')).toMatchObject({ kind: 'deleted' });
        expect(store.currentMask('a')).toBeNull();
        expect(api.calls).toMatchObject([
            { kind: 'remove', id: 'a', options: { fromHistory: true } }
        ]);
    });

    it('never trims a box or polygon annotation', async () => {
        const box: AnnotationView = {
            ...segmentation('box', '0110'),
            annotation_type: 'object_detection'
        };
        const polygon: AnnotationView = {
            ...segmentation('polygon', '0110'),
            annotation_type: 'polygon'
        };
        const { store, api, brush } = createTestStore([segmentation('a', '1000'), box, polygon]);

        store.stroke(brush('a', '0110'));
        await api.respond();

        expect(api.calls).toMatchObject([{ kind: 'update', id: 'a', bits: '1110' }]);
        expect(store.currentMask('box')).toBeNull();
        expect(store.currentMask('polygon')).toBeNull();
    });

    it('trims a mask that is hidden in the view', async () => {
        // Hiding is a view concern: the store trims every cached mask.
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('hidden', '0100')
        ]);

        store.stroke(brush('a', '0100'));
        await api.respond();

        expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'hidden', bits: '0000' });
    });

    it('is busy while a request is queued or in flight', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        expect(get(store.isBusy)).toBe(false);

        store.stroke(brush('a', '0110'));
        expect(get(store.isBusy)).toBe(true);

        await api.respond();
        expect(get(store.isBusy)).toBe(true);

        await api.respond();
        expect(get(store.isBusy)).toBe(false);
    });

    it('resolves whenIdle once the queue is empty', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));
        const idle = trackIdle(store.whenIdle());

        await api.respond();
        expect(idle.isIdle).toBe(false);

        await api.respond();
        expect(idle.isIdle).toBe(true);
    });

    it('is busy while a stroke is open, and whenIdle waits for it and its requests', async () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        const input = brush('a', '0100');
        const open = store.openStroke();
        const idle = trackIdle(store.whenIdle());
        expect(get(store.isBusy)).toBe(true);

        store.stroke({ ...input, open });
        await flushPromises();
        expect(open.isClosed).toBe(true);
        expect(idle.isIdle).toBe(false);

        await api.respond();
        expect(idle.isIdle).toBe(true);
        expect(get(store.isBusy)).toBe(false);
    });

    it('is idle once an open stroke closes without a hand-over', async () => {
        const { store } = createTestStore();
        const open = store.openStroke();
        const idle = trackIdle(store.whenIdle());

        open.close();
        open.close();
        await flushPromises();

        expect(idle.isIdle).toBe(true);
        expect(get(store.isBusy)).toBe(false);
    });

    it('sends nothing for a stroke whose open stroke is closed', () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);
        const input = brush('a', '0100');
        const open = store.openStroke();
        open.close();

        expect(store.stroke({ ...input, open })).toEqual({ kind: 'none' });
        expect(api.calls).toEqual([]);
    });

    it('does nothing for a stroke on a target that is not in the cache', () => {
        const { store, api, brush } = createTestStore([segmentation('a', '1000')]);

        expect(store.stroke(brush('gone', '0100'))).toEqual({ kind: 'none' });
        expect(api.calls).toEqual([]);
    });

    it('does nothing for a stroke on a target that the eraser deleted', () => {
        const { store, api, brush, eraser } = createTestStore([segmentation('a', '1000')]);
        store.stroke(eraser('a', '1000'));

        expect(store.stroke(brush('a', '0100'))).toEqual({ kind: 'none' });
        expect(api.calls).toMatchObject([{ kind: 'remove', id: 'a' }]);
    });

    it('refuses strokes after destroy and still sends what is queued', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        store.stroke(brush('a', '0110'));

        store.destroy();

        expect(store.stroke(brush('a', '0001'))).toEqual({ kind: 'refused' });
        await api.respond();
        expect(api.calls).toMatchObject([
            { kind: 'update', id: 'a', bits: '1110' },
            { kind: 'update', id: 'b', bits: '0001' }
        ]);
    });
});
