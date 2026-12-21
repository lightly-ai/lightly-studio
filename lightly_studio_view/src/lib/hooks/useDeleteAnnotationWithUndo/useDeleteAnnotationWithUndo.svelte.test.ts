import { beforeEach, describe, expect, it, vi } from 'vitest';
import { writable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { AnnotationCreateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST } from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import type { CardRequest, MaskEditStore } from '#lib/services/maskEditStore/index.ts';
import { useDeleteAnnotationWithUndo } from './useDeleteAnnotationWithUndo.svelte';

const mocks = vi.hoisted(() => ({
    deleteAnnotation: vi.fn(),
    createAnnotation: vi.fn(),
    maskEditStore: undefined as unknown,
    addDeleteToUndoStack: vi.fn(),
    sources: [] as unknown[] | undefined
}));

vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: () => ({ data: [{ annotation_label_id: 'l1' }] })
}));
vi.mock('#lib/hooks/useAnnotationCollections/useAnnotationCollections.ts', () => ({
    useAnnotationCollections: () => ({ data: mocks.sources })
}));
vi.mock('#lib/hooks/useCreateAnnotation/useCreateAnnotation.ts', () => ({
    useCreateAnnotation: () => ({ createAnnotation: mocks.createAnnotation })
}));
vi.mock('#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts', () => ({
    useDeleteAnnotation: () => ({ deleteAnnotation: mocks.deleteAnnotation })
}));
vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({ addReversibleAction: vi.fn() })
}));
vi.mock('#lib/services/addAnnotationDeleteToUndoStack.ts', () => ({
    addAnnotationDeleteToUndoStack: mocks.addDeleteToUndoStack
}));
vi.mock('#lib/contexts/maskEditStore.ts', () => ({
    useMaskEditStore: () => mocks.maskEditStore
}));
vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const annotation = { sample_id: 'a1', annotation_type: 'object_detection' } as AnnotationView;

/** A store that sends each queued request at once, and records the requests of each call. */
const createFakeStore = () => {
    const queueRequests = vi.fn((requests: CardRequest<unknown>[]) =>
        requests.map(({ send }) => send())
    );
    return { queueRequests } as unknown as MaskEditStore & { queueRequests: typeof queueRequests };
};

const provideStore = () => {
    const store = createFakeStore();
    mocks.maskEditStore = writable(store);
    return store;
};

const undoCallbacks = () => mocks.addDeleteToUndoStack.mock.calls[0][0];

describe('useDeleteAnnotationWithUndo', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.sources = [];
        mocks.maskEditStore = undefined;
        annotationIds.reset();
    });

    it('sends a card delete through the mask edit store', async () => {
        const store = provideStore();
        const refetch = vi.fn();
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        expect(await deleteWithUndo(annotation, refetch)).toBe(true);

        expect(store.queueRequests).toHaveBeenCalledExactlyOnceWith([
            { send: expect.any(Function), deletes: 'a1' }
        ]);
        expect(mocks.deleteAnnotation).toHaveBeenCalledExactlyOnceWith(
            'a1',
            'object_detection',
            'col-1',
            undefined
        );
        expect(mocks.addDeleteToUndoStack).toHaveBeenCalledOnce();
        expect(toast.success).toHaveBeenCalledWith('Annotation deleted successfully');
        expect(refetch).toHaveBeenCalled();
    });

    it('sends the create of its undo and the delete of its redo through the store', async () => {
        const store = provideStore();
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');
        await deleteWithUndo(annotation, vi.fn());
        // A navigation shares the next sample's store; the entry keeps the store of its action.
        const nextStore = provideStore();
        const input = { annotation_type: 'object_detection' } as AnnotationCreateInput;

        await undoCallbacks().createAnnotation(input, HISTORY_REQUEST);
        await undoCallbacks().deleteAnnotation('a1', 'object_detection', HISTORY_REQUEST);

        expect(store.queueRequests).toHaveBeenCalledTimes(3);
        expect(store.queueRequests).toHaveBeenLastCalledWith([
            { send: expect.any(Function), deletes: 'a1' }
        ]);
        expect(nextStore.queueRequests).not.toHaveBeenCalled();
        expect(mocks.createAnnotation).toHaveBeenCalledExactlyOnceWith(input, {
            ...HISTORY_REQUEST,
            collectionId: 'col-1'
        });
        expect(mocks.deleteAnnotation).toHaveBeenLastCalledWith(
            'a1',
            'object_detection',
            'col-1',
            HISTORY_REQUEST
        );
    });

    it('deletes directly without a mask edit store', async () => {
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        expect(await deleteWithUndo(annotation, vi.fn())).toBe(true);

        expect(mocks.deleteAnnotation).toHaveBeenCalledExactlyOnceWith(
            'a1',
            'object_detection',
            'col-1',
            undefined
        );
    });

    it('sends the delete with the ID that an undo queued before it re-created', async () => {
        const store = provideStore();
        const queued: CardRequest<unknown>[][] = [];
        store.queueRequests.mockImplementationOnce((requests) => {
            queued.push(requests);
            return [Promise.resolve()];
        });
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');
        await deleteWithUndo(annotation, vi.fn());

        annotationIds.replace('a1', 'a1-restored');
        await queued[0][0].send();

        expect(mocks.deleteAnnotation).toHaveBeenCalledExactlyOnceWith(
            'a1-restored',
            'object_detection',
            'col-1',
            undefined
        );
    });

    it('sends the delete, its undo and its redo to the collection of the action', async () => {
        const store = provideStore();
        const queued: CardRequest<unknown>[][] = [];
        store.queueRequests.mockImplementationOnce((requests) => {
            queued.push(requests);
            return [Promise.resolve()];
        });
        let collectionId = 'col-1';
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => collectionId);
        await deleteWithUndo(annotation, vi.fn());

        collectionId = 'col-2';
        await queued[0][0].send();
        await undoCallbacks().createAnnotation({} as AnnotationCreateInput, HISTORY_REQUEST);
        await undoCallbacks().deleteAnnotation('a1', 'object_detection', HISTORY_REQUEST);

        expect(mocks.deleteAnnotation.mock.calls.map((call) => call[2])).toEqual([
            'col-1',
            'col-1'
        ]);
        expect(mocks.createAnnotation.mock.lastCall?.[1].collectionId).toBe('col-1');
    });

    it('shows only its own toast when the delete fails', async () => {
        const store = provideStore();
        store.queueRequests.mockReturnValueOnce([Promise.reject(new Error('store internal'))]);
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        expect(await deleteWithUndo(annotation, vi.fn())).toBe(false);

        expect(toast.error).toHaveBeenCalledExactlyOnceWith(
            'Failed to delete annotation. Please try again.'
        );
        expect(mocks.addDeleteToUndoStack).not.toHaveBeenCalled();
    });

    it('adds the undo after the delete succeeded', async () => {
        const refetch = vi.fn();
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        expect(await deleteWithUndo(annotation, refetch)).toBe(true);

        expect(mocks.addDeleteToUndoStack).toHaveBeenCalledOnce();
        expect(refetch).toHaveBeenCalled();
    });

    it('passes the delete to the undo for its redo', async () => {
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        await deleteWithUndo(annotation, vi.fn());
        mocks.deleteAnnotation.mockClear();
        const { deleteAnnotation } = mocks.addDeleteToUndoStack.mock.calls[0][0];
        await deleteAnnotation('a1', 'object_detection', HISTORY_REQUEST);

        expect(mocks.deleteAnnotation).toHaveBeenCalledExactlyOnceWith(
            'a1',
            'object_detection',
            'col-1',
            HISTORY_REQUEST
        );
    });

    it('adds no undo when the delete fails', async () => {
        mocks.deleteAnnotation.mockRejectedValueOnce(new Error('offline'));
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        expect(await deleteWithUndo(annotation, vi.fn())).toBe(false);

        expect(mocks.addDeleteToUndoStack).not.toHaveBeenCalled();
    });

    it('shows no delete error when the refetch after a delete throws', async () => {
        const refetch = vi.fn(() => {
            throw new Error('refetch failed');
        });
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        await expect(deleteWithUndo(annotation, refetch)).rejects.toThrow('refetch failed');

        expect(mocks.addDeleteToUndoStack).toHaveBeenCalledOnce();
        expect(toast.error).not.toHaveBeenCalled();
    });

    it('deletes once while a delete runs', async () => {
        let finish = () => {};
        mocks.deleteAnnotation.mockReturnValueOnce(new Promise<void>((r) => (finish = r)));
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        const first = deleteWithUndo(annotation, vi.fn());
        expect(await deleteWithUndo(annotation, vi.fn())).toBe(false);
        finish();
        await first;

        expect(mocks.deleteAnnotation).toHaveBeenCalledOnce();
        expect(mocks.addDeleteToUndoStack).toHaveBeenCalledOnce();
    });

    it('deletes another annotation while a delete runs', async () => {
        let finish = () => {};
        mocks.deleteAnnotation.mockReturnValueOnce(new Promise<void>((r) => (finish = r)));
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        const first = deleteWithUndo(annotation, vi.fn());
        expect(await deleteWithUndo({ ...annotation, sample_id: 'a2' }, vi.fn())).toBe(true);
        finish();
        await first;

        expect(mocks.deleteAnnotation).toHaveBeenCalledTimes(2);
    });

    it('deletes nothing while the sources load', async () => {
        mocks.sources = undefined;
        const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => 'col-1');

        expect(await deleteWithUndo(annotation, vi.fn())).toBe(false);

        expect(mocks.deleteAnnotation).not.toHaveBeenCalled();
    });
});
