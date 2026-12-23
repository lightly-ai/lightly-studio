import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST, type ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import { annotationIds } from '#lib/services/annotationIdMap.ts';
import type { PolygonParts } from '#lib/utils/index.ts';
import { usePolygonSave } from './usePolygonSave';

const { updateAnnotations, addReversibleAction, trackEvent } = vi.hoisted(() => ({
    updateAnnotations: vi.fn(),
    addReversibleAction: vi.fn(),
    trackEvent: vi.fn()
}));

vi.mock('#lib/hooks/index.ts', async () => ({
    HISTORY_REQUEST: (
        await vi.importActual<typeof import('#lib/hooks/useReversibleActions.ts')>(
            '#lib/hooks/useReversibleActions.ts'
        )
    ).HISTORY_REQUEST,
    useUpdateAnnotationsMutation: () => ({ updateAnnotations }),
    useGlobalStorage: () => ({ addReversibleAction }),
    usePostHog: () => ({ trackEvent })
}));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const triangle = (offset: number): PolygonParts => [
    [
        [offset, offset],
        [offset + 10, offset],
        [offset + 10, offset + 10]
    ]
];

const previous = triangle(0);
const next = triangle(5);
const later = triangle(20);

const shownAnnotation = {
    sample_id: 'a',
    polygon_details: { x: 0, y: 0, width: 10, height: 10, polygons: previous }
} as AnnotationView;

const createDeferred = () => {
    let resolve!: () => void;
    let reject!: (error: Error) => void;
    const promise = new Promise<void>((resolvePromise, rejectPromise) => {
        resolve = resolvePromise;
        reject = rejectPromise;
    });
    return { promise, resolve, reject };
};

const setUp = (annotations: AnnotationView[] = [shownAnnotation]) => {
    const refetch = vi.fn();
    const hook = usePolygonSave({
        getCollectionId: () => 'c',
        getAnnotations: () => annotations,
        refetch
    });
    return { ...hook, refetch };
};

const getAddedAction = (): ReversibleAction => addReversibleAction.mock.calls[0][0];

describe('usePolygonSave', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        updateAnnotations.mockResolvedValue(undefined);
        vi.spyOn(console, 'error').mockImplementation(() => {});
    });

    afterEach(() => {
        annotationIds.reset();
    });

    it('saves the parts and adds one undo entry', async () => {
        const { save, refetch } = setUp();

        const saved = await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });

        expect(saved).toBe(true);
        expect(updateAnnotations).toHaveBeenCalledWith(
            [{ annotation_id: 'a', collection_id: 'c', polygons: next }],
            'c',
            {}
        );
        expect(refetch).toHaveBeenCalledOnce();
        expect(addReversibleAction).toHaveBeenCalledOnce();
        expect(getAddedAction().description).toBe('Edit polygon');
    });

    it('describes an added part as Add polygon part', async () => {
        const { save } = setUp();

        await save({ annotationId: 'a', previous, next, edit: 'add_part' });

        expect(getAddedAction().description).toBe('Add polygon part');
    });

    it('fires polygon_edited after success', async () => {
        const { save } = setUp();

        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });

        expect(trackEvent).toHaveBeenCalledWith('polygon_edited', {
            collection_id: 'c',
            edit: 'move_vertex'
        });
    });

    it('a failed save shows the toast, adds nothing and resolves false', async () => {
        updateAnnotations.mockRejectedValue(new Error('boom'));
        const { save, refetch } = setUp();

        const saved = await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });

        expect(saved).toBe(false);
        expect(toast.error).toHaveBeenCalledWith('Failed to save the polygon. Please try again.');
        expect(addReversibleAction).not.toHaveBeenCalled();
        expect(trackEvent).not.toHaveBeenCalled();
        expect(refetch).not.toHaveBeenCalled();
    });

    it('a save records the parts before the request, a failed save drops them', async () => {
        const request = createDeferred();
        updateAnnotations.mockReturnValue(request.promise);
        const { save, editedPolygons } = setUp();

        const saving = save({ annotationId: 'a', previous, next, edit: 'move_vertex' });

        expect(get(editedPolygons).a?.parts).toBe(next);
        expect(get(editedPolygons).a?.base).toBe(shownAnnotation);
        request.reject(new Error('boom'));
        await saving;
        expect(get(editedPolygons).a).toBeUndefined();
    });

    it('a failed save does not drop the entry of a newer save', async () => {
        const olderRequest = createDeferred();
        updateAnnotations.mockReturnValueOnce(olderRequest.promise);
        const { save, editedPolygons } = setUp();

        const olderSave = save({ annotationId: 'a', previous, next, edit: 'move_vertex' });
        await save({ annotationId: 'a', previous: next, next: later, edit: 'move_vertex' });
        olderRequest.reject(new Error('boom'));
        await olderSave;

        expect(get(editedPolygons).a?.parts).toBe(later);
    });

    it('overlapping failed saves do not show the parts of either', async () => {
        const olderRequest = createDeferred();
        const newerRequest = createDeferred();
        updateAnnotations
            .mockReturnValueOnce(olderRequest.promise)
            .mockReturnValueOnce(newerRequest.promise);
        const { save, editedPolygons } = setUp();

        const olderSave = save({ annotationId: 'a', previous, next, edit: 'move_vertex' });
        const newerSave = save({
            annotationId: 'a',
            previous: next,
            next: later,
            edit: 'move_vertex'
        });
        olderRequest.reject(new Error('boom'));
        await olderSave;
        newerRequest.reject(new Error('boom'));
        await newerSave;

        expect(get(editedPolygons).a).toBeUndefined();
    });

    it('a failed save after a saved edit shows that edit again, not the cached parts', async () => {
        const { save, editedPolygons } = setUp();
        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });
        updateAnnotations.mockRejectedValueOnce(new Error('boom'));

        await save({ annotationId: 'a', previous: next, next: later, edit: 'move_vertex' });

        expect(get(editedPolygons).a?.parts).toBe(next);
    });

    it('a failed undo after a saved edit shows that edit again, not the cached parts', async () => {
        const { save, editedPolygons } = setUp();
        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });
        updateAnnotations.mockRejectedValueOnce(new Error('boom'));

        await expect(getAddedAction().execute()).rejects.toThrow('boom');

        expect(get(editedPolygons).a?.parts).toBe(next);
    });

    it('undo records the previous parts and sends them with HISTORY_REQUEST', async () => {
        const { save, editedPolygons } = setUp();
        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });

        await getAddedAction().execute();

        expect(updateAnnotations).toHaveBeenLastCalledWith(
            [{ annotation_id: 'a', collection_id: 'c', polygons: previous }],
            'c',
            HISTORY_REQUEST
        );
        expect(get(editedPolygons).a?.parts).toBe(previous);
        expect(get(editedPolygons).a?.base).toBe(shownAnnotation);
    });

    it('undo targets the current ID after the annotation was re-created', async () => {
        const { save } = setUp();
        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });
        annotationIds.replace('a', 'b');

        await getAddedAction().execute();

        expect(updateAnnotations).toHaveBeenLastCalledWith(
            [{ annotation_id: 'b', collection_id: 'c', polygons: previous }],
            'c',
            HISTORY_REQUEST
        );
    });

    it('a write for an annotation that is not shown records nothing', async () => {
        const { save, editedPolygons } = setUp([]);

        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });

        expect(updateAnnotations).toHaveBeenCalledOnce();
        expect(get(editedPolygons)).toEqual({});
    });

    it('an undo for an annotation that is no longer shown drops its entry', async () => {
        const annotations = [shownAnnotation];
        const { save, editedPolygons } = setUp(annotations);
        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });
        annotations.length = 0;

        await getAddedAction().execute();

        expect(get(editedPolygons)).toEqual({});
    });

    it('a failed undo for an annotation that is no longer shown keeps its entry', async () => {
        const annotations = [shownAnnotation];
        const { save, editedPolygons } = setUp(annotations);
        await save({ annotationId: 'a', previous, next, edit: 'move_vertex' });
        annotations.length = 0;
        updateAnnotations.mockRejectedValueOnce(new Error('boom'));

        await expect(getAddedAction().execute()).rejects.toThrow('boom');

        expect(get(editedPolygons).a?.parts).toBe(next);
    });
});
