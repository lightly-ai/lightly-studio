import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { annotationIds } from '$lib/services/annotationIdMap';
import type { StrokeOutcome } from './createMaskEditStore';
import {
    createTestStore,
    flushPromises,
    maskFromBits,
    PARENT_SAMPLE_ID,
    segmentation
} from './tests/helpers';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const locked = (ids: string[]) => ({ lockedIds: new Set(ids) });

function appliedId(outcome: StrokeOutcome): string {
    if (outcome.kind !== 'applied')
        throw new Error(`Expected an applied stroke, got ${outcome.kind}`);
    return outcome.annotationId;
}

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
        annotationIds.reset();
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

    it('follows an ID that another undo entry replaced', async () => {
        const { store, api, brush } = createTestStore([
            segmentation('a', '1000'),
            segmentation('b', '0011')
        ]);
        annotationIds.replace('b', 'b2');

        store.stroke(brush('a', '0110'));
        await api.respond();

        expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'b2', bits: '0001' });
    });

    describe('creates', () => {
        it('gives a new annotation a placeholder and queues its create', () => {
            const { store, api, newStroke } = createTestStore();

            const placeholderId = appliedId(store.stroke(newStroke('0110', 'cat')));

            const origin = {
                kind: 'new',
                parentSampleId: PARENT_SAMPLE_ID,
                labelName: 'cat',
                annotationSource: null
            };
            expect(placeholderId).toMatch(/^placeholder-/);
            expect(get(store.edits).get(placeholderId)).toMatchObject({ kind: 'mask', origin });
            expect(store.currentMask(placeholderId)).toEqual(maskFromBits('0110'));
            expect(api.calls).toMatchObject([
                { kind: 'create', bits: '0110', origin, options: { fromHistory: true } }
            ]);
        });

        it('trims other annotations after the create', async () => {
            const { store, api, newStroke } = createTestStore([segmentation('a', '0011')]);

            store.stroke(newStroke('0110', 'cat'));
            expect(api.calls).toMatchObject([{ kind: 'create', bits: '0110' }]);

            await api.respond(segmentation('real', '0110'));
            expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'a', bits: '0001' });
        });

        it('sends nothing and shows "Invalid segmentation mask" for a first stroke over a locked annotation', () => {
            const { store, api, newStroke } = createTestStore([segmentation('a', '0110')]);

            const outcome = store.stroke({ ...newStroke('0110', 'cat'), ...locked(['a']) });

            expect(outcome).toEqual({ kind: 'invalid' });
            expect(toast.error).toHaveBeenCalledWith('Invalid segmentation mask');
            expect(api.calls).toEqual([]);
            expect(get(store.edits).size).toBe(0);
        });

        it('joins a second stroke in the same class to the pending create', async () => {
            const { store, api, onCreated, newStroke } = createTestStore();

            const first = store.stroke(newStroke('1000', 'cat'));
            const second = store.stroke(newStroke('0100', 'cat'));
            expect(second).toEqual(first);
            expect(api.calls).toHaveLength(1);

            await api.respond(segmentation('real', '1000'));
            expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'real', bits: '1100' });
            expect(onCreated).toHaveBeenCalledTimes(1);
            expect(onCreated).toHaveBeenCalledWith(
                appliedId(first),
                expect.objectContaining({ sample_id: 'real' })
            );
        });

        it('joins a stroke that started before the create returned and ended after it', async () => {
            const { store, api, newStroke } = createTestStore();
            const start = store.beginStroke();
            store.stroke(newStroke('1000', 'cat'));
            await api.respond(segmentation('real', '1000'));

            const outcome = store.stroke(newStroke('0100', 'cat', start));

            expect(outcome).toEqual({ kind: 'applied', annotationId: 'real' });
            expect(api.calls).toMatchObject([
                { kind: 'create', bits: '1000' },
                { kind: 'update', id: 'real', bits: '1100' }
            ]);
        });

        it('creates a second annotation for a stroke that started after the create returned', async () => {
            const { store, api, newStroke } = createTestStore();
            store.stroke(newStroke('1000', 'cat'));
            await api.respond(segmentation('real', '1000'));

            const secondId = appliedId(store.stroke(newStroke('0100', 'cat')));

            expect(secondId).not.toBe('real');
            expect(api.calls).toMatchObject([
                { kind: 'create', bits: '1000' },
                { kind: 'create', bits: '0100' }
            ]);
        });

        it('creates a second annotation for a stroke in another class or source', async () => {
            const { store, api, newStroke } = createTestStore();
            const fromModel = {
                ...newStroke('0010', 'cat'),
                newAnnotation: { labelName: 'cat', annotationSource: 'model' }
            };

            const ids = [
                appliedId(store.stroke(newStroke('1000', 'cat'))),
                appliedId(store.stroke(newStroke('0100', 'dog'))),
                appliedId(store.stroke(fromModel))
            ];
            // The queue sends one request at a time, so each create waits for the one before.
            expect(api.calls).toHaveLength(1);
            await api.respond(segmentation('real-cat', '1000'));
            await api.respond(segmentation('real-dog', '0100', 'dog'));

            expect(new Set(ids).size).toBe(3);
            expect(api.calls).toMatchObject([
                {
                    kind: 'create',
                    bits: '1000',
                    origin: { labelName: 'cat', annotationSource: null }
                },
                {
                    kind: 'create',
                    bits: '0100',
                    origin: { labelName: 'dog', annotationSource: null }
                },
                {
                    kind: 'create',
                    bits: '0010',
                    origin: { labelName: 'cat', annotationSource: 'model' }
                }
            ]);
        });

        it('creates a new annotation after an erase deleted the selected one', async () => {
            const { store, api, newStroke, eraser } = createTestStore();
            const firstId = appliedId(store.stroke(newStroke('1100', 'cat')));
            expect(store.stroke(eraser(firstId, '1100'))).toEqual({
                kind: 'deleted',
                annotationId: firstId
            });

            const secondId = appliedId(store.stroke(newStroke('0010', 'cat')));
            await api.respond(segmentation('real', '1100'));
            await api.respond();

            expect(secondId).not.toBe(firstId);
            expect(api.calls).toMatchObject([
                { kind: 'create', bits: '1100' },
                { kind: 'remove', id: 'real' },
                { kind: 'create', bits: '0010' }
            ]);
        });

        it('does not join a create whose annotation was deleted', async () => {
            const { store, api, newStroke, eraser } = createTestStore();
            const start = store.beginStroke();
            store.stroke(newStroke('1100', 'cat'));
            await api.respond(segmentation('real', '1100'));
            store.stroke(eraser('real', '1100'));

            store.stroke(newStroke('0010', 'cat', start));
            await api.respond();

            expect(api.calls).toMatchObject([
                { kind: 'create', bits: '1100' },
                { kind: 'remove', id: 'real' },
                { kind: 'create', bits: '0010' }
            ]);
        });

        it('keys the edit by the real ID once the create returns', async () => {
            const { store, api, newStroke } = createTestStore();
            const placeholderId = appliedId(store.stroke(newStroke('0110', 'cat')));

            await api.respond(segmentation('real', '0110'));

            expect([...get(store.edits).keys()]).toEqual(['real']);
            expect(store.currentMask('real')).toEqual(maskFromBits('0110'));
            expect(store.currentMask(placeholderId)).toBeNull();
        });

        it('does not call onCreated for a create that returns after destroy', async () => {
            const { store, api, onCreated, newStroke, eraser } = createTestStore();
            const placeholderId = appliedId(store.stroke(newStroke('1100', 'cat')));
            store.stroke(eraser(placeholderId, '0100'));

            store.destroy();
            await api.respond(segmentation('real', '1100'));

            expect(onCreated).not.toHaveBeenCalled();
            expect(api.calls[1]).toMatchObject({ kind: 'update', id: 'real', bits: '1000' });
        });

        it('does not call onCreated for a create whose annotation the eraser deleted', async () => {
            const { store, api, onCreated, newStroke, eraser } = createTestStore();
            const placeholderId = appliedId(store.stroke(newStroke('1100', 'cat')));
            store.stroke(eraser(placeholderId, '1100'));

            await api.respond(segmentation('real', '1100'));

            expect(onCreated).not.toHaveBeenCalled();
            expect(api.calls[1]).toMatchObject({ kind: 'remove', id: 'real' });
        });

        it('creates again after a create failed', async () => {
            const { store, api, newStroke } = createTestStore();
            const firstId = appliedId(store.stroke(newStroke('1000', 'cat')));
            await api.fail(new Error('create failed'));

            const secondId = appliedId(store.stroke(newStroke('0100', 'cat')));

            expect(secondId).not.toBe(firstId);
            expect(api.calls[1]).toMatchObject({ kind: 'create', bits: '0100' });
        });
    });
});
