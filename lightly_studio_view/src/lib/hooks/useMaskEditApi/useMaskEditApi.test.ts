import { beforeEach, describe, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/svelte-query';
import type {
    AnnotationCollectionView,
    AnnotationLabelTable,
    AnnotationView
} from '#lib/api/lightly_studio_local/index.ts';
import {
    readAnnotationCollectionsQueryKey,
    readAnnotationLabelsQueryKey
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { AnnotationClassNotAvailableError, HISTORY_REQUEST } from '#lib/hooks/index.ts';
import type { EncodedMask } from '#lib/services/maskEditStore/index.ts';
import { useMaskEditApi } from './useMaskEditApi';

const mocks = vi.hoisted(() => ({
    queryClient: undefined as unknown as QueryClient,
    readAnnotationLabels: vi.fn(),
    readAnnotationCollections: vi.fn(),
    createLabel: vi.fn(),
    createAnnotation: vi.fn(),
    updateAnnotations: vi.fn(),
    deleteAnnotation: vi.fn()
}));

vi.mock('@tanstack/svelte-query', async (importOriginal) => {
    const actual = await importOriginal<typeof import('@tanstack/svelte-query')>();
    return { ...actual, useQueryClient: () => mocks.queryClient };
});
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => {
    const actual =
        await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>();
    return {
        ...actual,
        readAnnotationLabels: mocks.readAnnotationLabels,
        readAnnotationCollections: mocks.readAnnotationCollections
    };
});
vi.mock('#lib/hooks/useCreateLabel/useCreateLabel.ts', async (importOriginal) => {
    const actual =
        await importOriginal<typeof import('#lib/hooks/useCreateLabel/useCreateLabel.ts')>();
    return { ...actual, useCreateLabel: () => ({ createLabel: mocks.createLabel }) };
});
vi.mock('#lib/hooks/useCreateAnnotation/useCreateAnnotation.ts', () => ({
    useCreateAnnotation: () => ({ createAnnotation: mocks.createAnnotation })
}));
vi.mock('#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts', () => ({
    useUpdateAnnotationsMutation: () => ({ updateAnnotations: mocks.updateAnnotations })
}));
vi.mock('#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts', () => ({
    useDeleteAnnotation: () => ({ deleteAnnotation: mocks.deleteAnnotation })
}));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'route-dataset', collection_id: 'route-col' } }
}));

const scope = { collectionId: 'col-1', datasetId: 'dataset-1' };
const mask: EncodedMask = {
    rle: [5, 3, 8],
    boundingBox: { x: 1, y: 2, width: 3, height: 4 }
};
const newOrigin = {
    kind: 'new' as const,
    parentSampleId: 'sample-1',
    labelName: 'cat',
    annotationSource: 'model-a'
};
const catLabel: AnnotationLabelTable = {
    dataset_id: 'dataset-1',
    annotation_label_name: 'cat',
    annotation_label_id: 'label-cat'
};
const sources = [
    { collection_id: 'source-col', name: 'model-b' }
] as unknown as AnnotationCollectionView[];

const existingAnnotation = {
    sample_id: 'a1',
    parent_sample_id: 'sample-1',
    annotation_type: 'segmentation_mask',
    annotation_collection_id: 'source-col',
    annotation_label: { annotation_label_name: 'cat' },
    segmentation_details: {
        x: 0,
        y: 0,
        width: 9,
        height: 9,
        segmentation_mask: [0, 81]
    },
    object_track_id: null
} as unknown as AnnotationView;

const serverResponse = <T>(data: T) => ({ data });

// Lets every settled promise run its callbacks.
const flushPromises = () => new Promise((resolve) => setTimeout(resolve));

const deferred = <T>() => {
    let resolve: (value: T) => void = () => {};
    const promise = new Promise<T>((r) => (resolve = r));
    return { promise, resolve };
};

describe('useMaskEditApi', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
        mocks.readAnnotationLabels.mockResolvedValue(serverResponse([catLabel]));
        mocks.readAnnotationCollections.mockResolvedValue(serverResponse(sources));
        mocks.createLabel.mockImplementation(async ({ annotation_label_name }) => ({
            annotation_label_id: `label-${annotation_label_name}`,
            annotation_label_name
        }));
        mocks.createAnnotation.mockResolvedValue({ sample_id: 'created' });
    });

    it('creates a new annotation in the class with that name', async () => {
        const api = useMaskEditApi()(scope);

        await expect(api.create(newOrigin, mask, {})).resolves.toEqual({ sample_id: 'created' });

        expect(mocks.createAnnotation).toHaveBeenCalledExactlyOnceWith(
            {
                parent_sample_id: 'sample-1',
                annotation_type: 'segmentation_mask',
                annotation_label_id: 'label-cat',
                annotation_collection_name: 'model-a',
                segmentation_mask: [5, 3, 8],
                x: 1,
                y: 2,
                width: 3,
                height: 4
            },
            { collectionId: 'col-1' }
        );
        expect(mocks.createLabel).not.toHaveBeenCalled();
    });

    it('creates in the default source when the origin has no source', async () => {
        const api = useMaskEditApi()(scope);

        await api.create({ ...newOrigin, annotationSource: null }, mask, {});

        expect(mocks.createAnnotation.mock.calls[0][0].annotation_collection_name).toBeUndefined();
    });

    it('creates a missing class first', async () => {
        const api = useMaskEditApi()(scope);

        await api.create({ ...newOrigin, labelName: 'dog' }, mask, {});

        expect(mocks.createLabel).toHaveBeenCalledExactlyOnceWith(
            { dataset_id: 'dataset-1', annotation_label_name: 'dog' },
            'col-1'
        );
        expect(mocks.createAnnotation.mock.calls[0][0].annotation_label_id).toBe('label-dog');
    });

    it('rejects with AnnotationClassNotAvailableError when it may not create the class', async () => {
        mocks.createLabel.mockRejectedValue(new AnnotationClassNotAvailableError('dog'));
        const api = useMaskEditApi()(scope);

        await expect(
            api.create({ ...newOrigin, labelName: 'dog' }, mask, {})
        ).rejects.toBeInstanceOf(AnnotationClassNotAvailableError);
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
    });

    it('waits for the class list before it looks for the class', async () => {
        const labels = deferred<{ data: AnnotationLabelTable[] }>();
        mocks.readAnnotationLabels.mockReturnValue(labels.promise);
        const api = useMaskEditApi()(scope);

        const created = api.create(newOrigin, mask, {});
        await vi.waitFor(() => expect(mocks.readAnnotationLabels).toHaveBeenCalled());
        await flushPromises();
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
        labels.resolve(serverResponse([catLabel]));
        await created;

        expect(mocks.createLabel).not.toHaveBeenCalled();
        expect(mocks.createAnnotation.mock.calls[0][0].annotation_label_id).toBe('label-cat');
    });

    it('creates a new class once for two overlapping creates in it', async () => {
        const createApi = useMaskEditApi();
        const dogOrigin = { ...newOrigin, labelName: 'dog' };

        await Promise.all([
            createApi(scope).create(dogOrigin, mask, {}),
            createApi(scope).create(dogOrigin, mask, {})
        ]);

        expect(mocks.createLabel).toHaveBeenCalledOnce();
        const labelIds = mocks.createAnnotation.mock.calls.map(
            ([input]) => input.annotation_label_id
        );
        expect(labelIds).toEqual(['label-dog', 'label-dog']);
    });

    it('finds a class that an earlier hook instance created', async () => {
        const labelsKey = readAnnotationLabelsQueryKey({ path: { collection_id: 'col-1' } });
        mocks.queryClient.setQueryData(labelsKey, [catLabel]);
        const dogLabel = {
            ...catLabel,
            annotation_label_name: 'dog',
            annotation_label_id: 'l-dog'
        };
        mocks.readAnnotationLabels.mockResolvedValue(serverResponse([catLabel, dogLabel]));
        const api = useMaskEditApi()(scope);

        await api.create({ ...newOrigin, labelName: 'dog' }, mask, {});

        expect(mocks.createLabel).not.toHaveBeenCalled();
        expect(mocks.createAnnotation.mock.calls[0][0].annotation_label_id).toBe('l-dog');
    });

    it('re-creates an existing annotation in its class and source', async () => {
        const api = useMaskEditApi()(scope);

        await api.create(
            { kind: 'existing', annotation: existingAnnotation },
            mask,
            HISTORY_REQUEST
        );

        expect(mocks.createAnnotation).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({
                parent_sample_id: 'sample-1',
                annotation_type: 'segmentation_mask',
                annotation_label_id: 'label-cat',
                annotation_collection_name: 'model-b',
                segmentation_mask: [5, 3, 8],
                x: 1,
                y: 2,
                width: 3,
                height: 4
            }),
            { ...HISTORY_REQUEST, collectionId: 'col-1' }
        );
    });

    it('re-creates an existing annotation in a source that an earlier hook instance created', async () => {
        const sourcesKey = readAnnotationCollectionsQueryKey({ path: { collection_id: 'col-1' } });
        mocks.queryClient.setQueryData(sourcesKey, []);
        const api = useMaskEditApi()(scope);

        await api.create({ kind: 'existing', annotation: existingAnnotation }, mask, {});

        expect(mocks.createAnnotation.mock.calls[0][0].annotation_collection_name).toBe('model-b');
    });

    it('fails the re-create of an existing annotation whose source is not in the list', async () => {
        mocks.readAnnotationCollections.mockResolvedValue(serverResponse([]));
        const api = useMaskEditApi()(scope);

        await expect(
            api.create({ kind: 'existing', annotation: existingAnnotation }, mask, {})
        ).rejects.toThrow();

        expect(mocks.createAnnotation).not.toHaveBeenCalled();
    });

    it('updates with the mask and bounding box', async () => {
        const api = useMaskEditApi()(scope);

        await api.update('a1', mask, HISTORY_REQUEST);

        expect(mocks.updateAnnotations).toHaveBeenCalledExactlyOnceWith(
            [
                {
                    annotation_id: 'a1',
                    collection_id: 'col-1',
                    segmentation_mask: [5, 3, 8],
                    bounding_box: { x: 1, y: 2, width: 3, height: 4 }
                }
            ],
            'col-1',
            HISTORY_REQUEST
        );
    });

    it('deletes with the options', async () => {
        const api = useMaskEditApi()(scope);

        await api.remove('a1', 'segmentation_mask', HISTORY_REQUEST);

        expect(mocks.deleteAnnotation).toHaveBeenCalledExactlyOnceWith(
            'a1',
            'segmentation_mask',
            'col-1',
            HISTORY_REQUEST
        );
    });

    it('sends every request to the collection of its scope, also when the route changed', async () => {
        const api = useMaskEditApi()({ collectionId: 'col-2', datasetId: 'dataset-2' });

        await api.create({ ...newOrigin, labelName: 'dog' }, mask, {});
        await api.create({ kind: 'existing', annotation: existingAnnotation }, mask, {});
        await api.update('a1', mask, {});
        await api.remove('a1', 'segmentation_mask', {});

        expect(mocks.readAnnotationLabels).toHaveBeenCalledWith(
            expect.objectContaining({ path: { collection_id: 'col-2' } })
        );
        expect(mocks.readAnnotationCollections).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({ path: { collection_id: 'col-2' } })
        );
        expect(mocks.createLabel).toHaveBeenCalledWith(
            { dataset_id: 'dataset-2', annotation_label_name: 'dog' },
            'col-2'
        );
        expect(mocks.createAnnotation.mock.calls.map(([, options]) => options)).toEqual([
            { collectionId: 'col-2' },
            { collectionId: 'col-2' }
        ]);
        expect(mocks.updateAnnotations.mock.calls[0][1]).toBe('col-2');
        expect(mocks.deleteAnnotation.mock.calls[0][2]).toBe('col-2');
    });
});
