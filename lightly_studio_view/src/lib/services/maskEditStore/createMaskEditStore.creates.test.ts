import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import type { StrokeOutcome } from './createMaskEditStore';
import {
    createTestStore,
    maskFromBits,
    PARENT_SAMPLE_ID,
    segmentation
} from './tests/maskEditStore.testHelpers';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

function appliedId(outcome: StrokeOutcome): string {
    if (outcome.kind !== 'applied')
        throw new Error(`Expected an applied stroke, got ${outcome.kind}`);
    return outcome.annotationId;
}

describe('createMaskEditStore creates', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        annotationIds.reset();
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

        const outcome = store.stroke({ ...newStroke('0110', 'cat'), lockedIds: new Set(['a']) });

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
        const { store, api, cache, newStroke } = createTestStore();
        const firstId = appliedId(store.stroke(newStroke('1000', 'cat')));
        await api.fail(new Error('create failed'));
        cache.emitLoaded();

        const secondId = appliedId(store.stroke(newStroke('0100', 'cat')));

        expect(secondId).not.toBe(firstId);
        expect(api.calls[1]).toMatchObject({ kind: 'create', bits: '0100' });
    });
});
