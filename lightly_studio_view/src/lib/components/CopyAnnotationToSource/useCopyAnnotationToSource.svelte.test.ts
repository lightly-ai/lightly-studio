import { expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST } from '#lib/hooks/useReversibleActions.ts';
import { useCopyAnnotationToSource } from './useCopyAnnotationToSource.svelte';

const mocks = vi.hoisted(() => ({
    create: vi.fn(),
    remove: vi.fn(),
    undo: vi.fn(),
    error: vi.fn()
}));
vi.mock('#lib/hooks/index.ts', () => ({
    useAnnotationCollections: () => ({ data: [] }),
    useAnnotationLabels: () => ({
        data: [{ annotation_label_name: 'car', annotation_label_id: 'class' }]
    }),
    useCreateAnnotation: () => ({ createAnnotation: mocks.create }),
    useDeleteAnnotation: () => ({ deleteAnnotation: mocks.remove })
}));
vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({ addReversibleAction: mocks.undo })
}));
vi.mock('svelte-sonner', () => ({ toast: { error: mocks.error } }));
const bounds = { x: 1, y: 2, width: 3, height: 4 };
const annotation: AnnotationView = {
    sample_id: 'original',
    parent_sample_id: 'image',
    annotation_collection_id: 'predictions',
    annotation_type: 'classification',
    annotation_label: { annotation_label_name: 'car' },
    confidence: 0.9,
    created_at: new Date()
};
const params = () => ({ collectionId: 'images', annotation, onCopied: vi.fn() });

it.each(['classification', 'object_detection', 'segmentation_mask'] as const)(
    'copies %s geometry and class without confidence, and undoes only the copy',
    async (annotation_type) => {
        const original = Object.freeze({
            ...annotation,
            annotation_type,
            object_detection_details: annotation_type === 'object_detection' ? bounds : undefined,
            segmentation_details:
                annotation_type === 'segmentation_mask'
                    ? { ...bounds, segmentation_mask: [0, 2, 3] }
                    : undefined
        });
        mocks.create.mockResolvedValue({ ...original, sample_id: 'copy' });
        const current = { ...params(), annotation: original };
        const action = useCopyAnnotationToSource(() => current);
        expect(await action.copy('human')).toBe(true);
        expect(mocks.create).toHaveBeenLastCalledWith({
            parent_sample_id: 'image',
            annotation_type,
            annotation_label_id: 'class',
            annotation_collection_name: 'human',
            ...original.object_detection_details,
            ...original.segmentation_details
        });
        expect(mocks.undo.mock.lastCall![0].description).toBe(
            'Duplicate annotation to another annotation source'
        );
        current.collectionId = 'another-collection';
        await mocks.undo.mock.lastCall![0].execute();
        expect(mocks.remove).toHaveBeenLastCalledWith(
            'copy',
            annotation_type,
            'images',
            HISTORY_REQUEST
        );
    }
);

it('copies a polygon with its vertices', async () => {
    const polygons: [number, number][][] = [
        [
            [0, 0],
            [10, 0],
            [10, 10]
        ]
    ];
    const original: AnnotationView = {
        ...annotation,
        annotation_type: 'polygon',
        polygon_details: { ...bounds, polygons }
    };
    mocks.create.mockResolvedValue({ ...original, sample_id: 'copy' });
    const action = useCopyAnnotationToSource(() => ({ ...params(), annotation: original }));

    expect(await action.copy('human')).toBe(true);

    expect(mocks.create).toHaveBeenLastCalledWith(
        expect.objectContaining({ annotation_type: 'polygon', polygons })
    );
});

it('blocks repeated requests, reports failure, and allows retry', async () => {
    vi.resetAllMocks();
    mocks.create
        .mockRejectedValueOnce(new Error('offline'))
        .mockResolvedValueOnce({ ...annotation, sample_id: 'copy' });
    const action = useCopyAnnotationToSource(params);
    const request = action.copy('human');
    expect(await action.copy('human')).toBe(false);
    expect(mocks.create).toHaveBeenCalledOnce();
    expect(await request).toBe(false);
    expect(mocks.error).toHaveBeenCalled();
    expect(mocks.undo).not.toHaveBeenCalled();
    expect(await action.copy('human')).toBe(true);
});

it('adds a redo that copies the annotation again', async () => {
    mocks.create.mockResolvedValue({ ...annotation, sample_id: 'copy' });
    await useCopyAnnotationToSource(() => params()).copy('human');
    mocks.create.mockClear();

    await mocks.undo.mock.lastCall![0].redo();

    expect(mocks.create).toHaveBeenCalledWith(
        expect.objectContaining({
            annotation_label_id: 'class',
            annotation_type: 'classification'
        }),
        HISTORY_REQUEST
    );
});
