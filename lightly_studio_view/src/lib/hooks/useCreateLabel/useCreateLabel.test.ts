import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createMutation } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { useCanCreateAnnotationClass } from '#lib/hooks/useCanCreateAnnotationClass/useCanCreateAnnotationClass.ts';
import {
    AnnotationClassNotAvailableError,
    getCreateLabelErrorMessage,
    useCreateLabel
} from './useCreateLabel';

vi.mock('@tanstack/svelte-query', async (importOriginal) => {
    const actual = await importOriginal<typeof import('@tanstack/svelte-query')>();
    return { ...actual, createMutation: vi.fn() };
});

vi.mock('#lib/hooks/useCanCreateAnnotationClass/useCanCreateAnnotationClass.ts', () => ({
    useCanCreateAnnotationClass: vi.fn()
}));

vi.mock('svelte-sonner', () => ({
    toast: { error: vi.fn() }
}));

describe('useCreateLabel', () => {
    const label = { annotation_label_id: 'l1', annotation_label_name: 'cat' };
    const mutateAsync = vi.fn();

    beforeEach(() => {
        vi.clearAllMocks();
        mutateAsync.mockResolvedValue(label);
        vi.mocked(createMutation).mockReturnValue({
            mutateAsync
        } as unknown as ReturnType<typeof createMutation>);
    });

    it('rejects without a request below editor', async () => {
        vi.mocked(useCanCreateAnnotationClass).mockReturnValue(false);

        const { createLabel, canCreateLabel } = useCreateLabel({ getCollectionId: () => 'c1' });
        const result = createLabel({ dataset_id: 'd', annotation_label_name: 'cat' });

        await expect(result).rejects.toBeInstanceOf(AnnotationClassNotAvailableError);
        await expect(result).rejects.toThrow(
            'Class "cat" is no longer available. Choose another class.'
        );
        expect(mutateAsync).not.toHaveBeenCalled();
        expect(toast.error).not.toHaveBeenCalled();
        expect(canCreateLabel).toBe(false);
    });

    it('creates the class for editors', async () => {
        vi.mocked(useCanCreateAnnotationClass).mockReturnValue(true);
        const body = { dataset_id: 'd', annotation_label_name: 'cat' };

        const { createLabel, canCreateLabel } = useCreateLabel({ getCollectionId: () => 'c1' });

        await expect(createLabel(body)).resolves.toEqual(label);
        expect(mutateAsync).toHaveBeenCalledWith({ path: { collection_id: 'c1' }, body });
        expect(canCreateLabel).toBe(true);
    });

    it('rejects with the request error and passes no per-call callbacks', async () => {
        // TanStack drops per-call callbacks when the observer unmounts, so the hook must not
        // pass any.
        vi.mocked(useCanCreateAnnotationClass).mockReturnValue(true);
        const error = new Error('offline');
        mutateAsync.mockRejectedValueOnce(error);

        const { createLabel } = useCreateLabel({ getCollectionId: () => 'c1' });

        await expect(createLabel({ dataset_id: 'd', annotation_label_name: 'cat' })).rejects.toBe(
            error
        );
        expect(mutateAsync.mock.calls[0]).toHaveLength(1);
    });

    it('creates the class in the collection it is given', async () => {
        vi.mocked(useCanCreateAnnotationClass).mockReturnValue(true);
        const body = { dataset_id: 'd', annotation_label_name: 'cat' };

        const { createLabel } = useCreateLabel({ getCollectionId: () => 'c1' });
        await createLabel(body, 'c2');

        expect(mutateAsync).toHaveBeenCalledExactlyOnceWith({
            path: { collection_id: 'c2' },
            body
        });
    });
});

describe('getCreateLabelErrorMessage', () => {
    it('returns the error text for a class that is not available', () => {
        expect(
            getCreateLabelErrorMessage(new AnnotationClassNotAvailableError('cat'), 'fallback')
        ).toBe('Class "cat" is no longer available. Choose another class.');
    });

    it('returns the fallback for other errors', () => {
        expect(getCreateLabelErrorMessage(new Error('x'), 'fallback')).toBe('fallback');
    });
});
