import { beforeEach, describe, expect, it, vi } from 'vitest';
import { readAnnotationLabelsQueryKey } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import {
    HISTORY_REQUEST,
    useReversibleActions,
    type ReversibleAction
} from '#lib/hooks/useReversibleActions.ts';
import { useSaveAnnotationPreviews } from './useSaveAnnotationPreviews';

const mocks = vi.hoisted(() => ({
    addReversibleAction: vi.fn(),
    createAnnotation: vi.fn(),
    deleteAnnotation: vi.fn(),
    createLabel: vi.fn(),
    fetchQuery: vi.fn(),
    invalidateQueries: vi.fn(),
    refetch: vi.fn(),
    refetchSample: vi.fn()
}));

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    useQueryClient: () => ({
        fetchQuery: mocks.fetchQuery,
        invalidateQueries: mocks.invalidateQueries
    })
}));
vi.mock('#lib/hooks/index.ts', async () => {
    const { useReversibleActions } = await import('#lib/hooks/useReversibleActions.ts');
    return {
        useCreateAnnotation: () => ({
            createAnnotation: mocks.createAnnotation,
            refetch: mocks.refetch
        }),
        useCreateLabel: () => ({ createLabel: mocks.createLabel }),
        useDeleteAnnotation: () => ({ deleteAnnotation: mocks.deleteAnnotation }),
        useGlobalStorage: () => ({
            addReversibleAction: mocks.addReversibleAction,
            getHistoryGeneration: useReversibleActions().getHistoryGeneration,
            reversibleActions: useReversibleActions().reversibleActions
        })
    };
});

const makePreview = (x: number) => ({
    bbox: { x, y: 0, width: 1, height: 1 },
    segmentation_mask: [x, 1],
    score: null
});
const first = makePreview(1);
const second = makePreview(2);

const hookParams = {
    getCollectionId: () => 'collection-1',
    getDatasetId: () => 'dataset-1',
    getRefetchSample: () => mocks.refetchSample
};
const SKIP_REFRESH_HISTORY_REQUEST = { ...HISTORY_REQUEST, skipRefetch: true };

const getUndoEntries = () =>
    mocks.addReversibleAction.mock.calls.map(([action]) => action as ReversibleAction);

const save = (onPreviewSaved: (preview: unknown) => void) =>
    useSaveAnnotationPreviews(hookParams).saveAnnotationPreviews({
        sampleId: 'sample-1',
        saveAs: 'mask',
        annotationSource: 'source',
        previews: [
            { preview: first, className: 'cat' },
            { preview: second, className: 'cat' }
        ],
        onPreviewSaved
    });

describe('useSaveAnnotationPreviews', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.createLabel.mockResolvedValue({ annotation_label_id: 'label-1' });
        mocks.fetchQuery.mockResolvedValue([]);
    });

    it('creates a new class once and refreshes the labels and annotations once', async () => {
        const onPreviewSaved = vi.fn();
        mocks.createAnnotation.mockResolvedValue({});

        await save(onPreviewSaved);

        expect(mocks.createLabel.mock.calls).toEqual([
            [{ dataset_id: 'dataset-1', annotation_label_name: 'cat' }]
        ]);
        expect(mocks.createAnnotation).toHaveBeenCalledTimes(2);
        expect(mocks.invalidateQueries).toHaveBeenCalledTimes(1);
        expect(mocks.invalidateQueries).toHaveBeenCalledWith({
            queryKey: readAnnotationLabelsQueryKey({ path: { collection_id: 'collection-1' } })
        });
        expect(mocks.refetch).toHaveBeenCalledTimes(1);
        expect(onPreviewSaved.mock.calls).toEqual([[first], [second]]);
    });

    it('adds one undo entry that deletes all the saved annotations', async () => {
        mocks.createAnnotation
            .mockResolvedValueOnce({ sample_id: 'a1', annotation_type: 'segmentation_mask' })
            .mockResolvedValueOnce({ sample_id: 'a2', annotation_type: 'segmentation_mask' });

        await save(vi.fn());
        mocks.refetch.mockClear();
        const [entry] = getUndoEntries();
        await entry.execute();

        expect(getUndoEntries()).toHaveLength(1);
        expect(entry.description).toBe('Create 2 annotations');
        expect(mocks.deleteAnnotation.mock.calls).toEqual([
            ['a1', 'segmentation_mask', undefined, SKIP_REFRESH_HISTORY_REQUEST],
            ['a2', 'segmentation_mask', undefined, SKIP_REFRESH_HISTORY_REQUEST]
        ]);
        expect(mocks.refetch).toHaveBeenCalledOnce();
        expect(mocks.refetchSample).toHaveBeenCalledOnce();
    });

    it('re-creates the saved annotations on redo and refreshes once', async () => {
        mocks.createAnnotation
            .mockResolvedValueOnce({ sample_id: 'a1', annotation_type: 'segmentation_mask' })
            .mockResolvedValueOnce({ sample_id: 'a2', annotation_type: 'segmentation_mask' });
        await save(vi.fn());
        const savedInputs = mocks.createAnnotation.mock.calls.map(([input]) => input);
        const [entry] = getUndoEntries();
        await entry.execute();
        mocks.createAnnotation.mockClear().mockResolvedValue({ sample_id: 'r' });
        mocks.refetch.mockClear();
        mocks.refetchSample.mockClear();

        await entry.redo!();

        expect(mocks.createAnnotation.mock.calls).toEqual(
            savedInputs.map((input) => [input, SKIP_REFRESH_HISTORY_REQUEST])
        );
        expect(mocks.refetch).toHaveBeenCalledOnce();
        expect(mocks.refetchSample).toHaveBeenCalledOnce();
    });

    it('adds no undo entry when the history is cleared while a create is pending', async () => {
        let resolveCreate: (annotation: object) => void = () => {};
        mocks.createAnnotation.mockReturnValue(
            new Promise((resolve) => {
                resolveCreate = resolve;
            })
        );

        const pendingSave = save(vi.fn());
        await vi.waitFor(() => expect(mocks.createAnnotation).toHaveBeenCalled());
        useReversibleActions().clearReversibleActions();
        resolveCreate({ sample_id: 'a1', annotation_type: 'segmentation_mask' });
        await pendingSave;

        expect(mocks.addReversibleAction).not.toHaveBeenCalled();
        expect(mocks.refetch).toHaveBeenCalledOnce();
    });

    it('refreshes the labels when a class creation fails after another one', async () => {
        const previews = [
            { preview: first, className: 'cat' },
            { preview: second, className: 'dog' }
        ];
        mocks.createLabel
            .mockResolvedValueOnce({ annotation_label_id: 'label-cat' })
            .mockRejectedValueOnce(new Error('create failed'));

        await expect(
            useSaveAnnotationPreviews(hookParams).saveAnnotationPreviews({
                sampleId: 'sample-1',
                saveAs: 'mask',
                annotationSource: 'source',
                previews,
                onPreviewSaved: vi.fn()
            })
        ).rejects.toThrow('create failed');

        expect(mocks.invalidateQueries).toHaveBeenCalledTimes(1);
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
        expect(mocks.addReversibleAction).not.toHaveBeenCalled();
    });

    it('uses an existing class without creating it', async () => {
        mocks.fetchQuery.mockResolvedValue([
            { annotation_label_name: 'cat', annotation_label_id: 'label-cat' }
        ]);
        mocks.createAnnotation.mockResolvedValue({});

        await save(vi.fn());

        expect(mocks.createLabel).not.toHaveBeenCalled();
        expect(mocks.invalidateQueries).not.toHaveBeenCalled();
        expect(mocks.createAnnotation).toHaveBeenCalledWith(
            expect.objectContaining({ annotation_label_id: 'label-cat' }),
            { skipRefetch: true }
        );
    });

    it('reports only the saved previews and rejects when a create fails', async () => {
        const onPreviewSaved = vi.fn();
        const error = new Error('create failed');
        mocks.createAnnotation.mockResolvedValueOnce({}).mockRejectedValueOnce(error);

        await expect(save(onPreviewSaved)).rejects.toBe(error);

        expect(onPreviewSaved.mock.calls).toEqual([[first]]);
        expect(mocks.refetch).toHaveBeenCalledTimes(1);
    });

    it('undoes the saved preview before an earlier delete', async () => {
        const history = useReversibleActions();
        history.clearReversibleActions();
        mocks.addReversibleAction.mockImplementationOnce(history.addReversibleAction);
        const restoreDeletedPolygons = vi.fn();
        history.addReversibleAction({
            id: 'delete-polygons',
            description: 'Delete annotation',
            execute: restoreDeletedPolygons,
            timestamp: new Date(),
            groupId: 'annotation-delete'
        });
        mocks.createAnnotation.mockResolvedValue({
            sample_id: 'mask-1',
            annotation_type: 'segmentation_mask'
        });

        await save(vi.fn());
        await history.undo();

        expect(mocks.deleteAnnotation).toHaveBeenCalledTimes(2);
        expect(restoreDeletedPolygons).not.toHaveBeenCalled();
    });

    it('undoes an edit made during the save before the save', async () => {
        const history = useReversibleActions();
        history.clearReversibleActions();
        mocks.addReversibleAction.mockImplementationOnce(history.addReversibleAction);
        let resolveCreate: (annotation: object) => void = () => {};
        mocks.createAnnotation.mockReturnValue(
            new Promise((resolve) => {
                resolveCreate = resolve;
            })
        );
        const pendingSave = save(vi.fn());
        await vi.waitFor(() => expect(mocks.createAnnotation).toHaveBeenCalled());
        const revertClassChange = vi.fn();
        history.addReversibleAction({
            id: 'class-change',
            description: 'Change class',
            execute: revertClassChange,
            timestamp: new Date(),
            groupId: 'annotation-update'
        });
        resolveCreate({ sample_id: 'mask-1', annotation_type: 'segmentation_mask' });
        await pendingSave;

        await history.undo();

        expect(revertClassChange).toHaveBeenCalledOnce();
        expect(mocks.deleteAnnotation).not.toHaveBeenCalled();
    });

    it('keeps an undo entry for the annotations saved before a create fails', async () => {
        mocks.createAnnotation
            .mockResolvedValueOnce({ sample_id: 'a1', annotation_type: 'segmentation_mask' })
            .mockRejectedValueOnce(new Error('create failed'));

        await expect(save(vi.fn())).rejects.toThrow('create failed');
        const [entry] = getUndoEntries();
        await entry.execute();

        expect(entry.description).toBe('Create annotation');
        expect(mocks.deleteAnnotation.mock.calls.map(([id]) => id)).toEqual(['a1']);
    });

    it('reuses a class created by a failed call on retry', async () => {
        const hook = useSaveAnnotationPreviews(hookParams);
        const params = {
            sampleId: 'sample-1',
            saveAs: 'mask' as const,
            annotationSource: 'source',
            onPreviewSaved: vi.fn()
        };
        mocks.createAnnotation
            .mockResolvedValueOnce({})
            .mockRejectedValueOnce(new Error('create failed'))
            .mockResolvedValueOnce({});

        await expect(
            hook.saveAnnotationPreviews({
                ...params,
                previews: [
                    { preview: first, className: 'cat' },
                    { preview: second, className: 'cat' }
                ]
            })
        ).rejects.toThrow('create failed');
        mocks.fetchQuery.mockResolvedValue([
            { annotation_label_name: 'cat', annotation_label_id: 'label-1' }
        ]);
        await hook.saveAnnotationPreviews({
            ...params,
            previews: [{ preview: second, className: 'cat' }]
        });

        expect(mocks.createLabel).toHaveBeenCalledTimes(1);
        expect(mocks.createAnnotation).toHaveBeenLastCalledWith(
            expect.objectContaining({ annotation_label_id: 'label-1' }),
            { skipRefetch: true }
        );
    });
});
