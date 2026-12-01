import { describe, expect, it, vi } from 'vitest';
import { useAnnotation } from './useAnnotation';

const updateAnnotations = vi.fn().mockResolvedValue(undefined);

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@tanstack/svelte-query')>()),
    createQuery: vi.fn(() => ({})),
    useQueryClient: () => ({ invalidateQueries: vi.fn() })
}));
vi.mock('../useUpdateAnnotationsMutation/useUpdateAnnotationsMutation', () => ({
    useUpdateAnnotationsMutation: () => ({ updateAnnotations })
}));
vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

describe('useAnnotation', () => {
    it('refreshes the parent once on refetch and once after a save', async () => {
        const onUpdate = vi.fn();
        const { refetch, updateAnnotation } = useAnnotation(() => ({
            collectionId: 'images',
            annotationId: 'annotation',
            onUpdate
        }));

        refetch();
        expect(onUpdate).toHaveBeenCalledTimes(1);

        await updateAnnotation({ annotation_id: 'annotation', collection_id: 'images' });
        expect(onUpdate).toHaveBeenCalledTimes(2);
    });

    it('updateAnnotationOrThrow refreshes after a save and rejects when the save fails', async () => {
        const onUpdate = vi.fn();
        const { updateAnnotationOrThrow } = useAnnotation(() => ({
            collectionId: 'images',
            annotationId: 'annotation',
            onUpdate
        }));
        const input = { annotation_id: 'annotation', collection_id: 'images' };

        await updateAnnotationOrThrow(input);
        expect(onUpdate).toHaveBeenCalledTimes(1);

        updateAnnotations.mockRejectedValueOnce(new Error('boom'));
        await expect(updateAnnotationOrThrow(input)).rejects.toThrow('boom');
        expect(onUpdate).toHaveBeenCalledTimes(1);
    });

    it('passes the request options of an undo or a redo to the update', async () => {
        const { updateAnnotation, updateAnnotationOrThrow } = useAnnotation(() => ({
            collectionId: 'images',
            annotationId: 'annotation'
        }));
        const input = { annotation_id: 'annotation', collection_id: 'images' };
        const options = { fromHistory: true };

        await updateAnnotation(input, options);
        await updateAnnotationOrThrow(input, options);

        expect(updateAnnotations.mock.calls.slice(-2)).toEqual([
            [[input], undefined, options],
            [[input], undefined, options]
        ]);
    });
});
