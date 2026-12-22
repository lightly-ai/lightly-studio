import { render, waitFor } from '@testing-library/svelte';
import { QueryClient } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { getAnnotationWithPayloadQueryKey } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { getAnnotationWithPayload } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { useAnnotationDetails } from './useAnnotationsDetails';

const { updateAnnotations } = vi.hoisted(() => ({ updateAnnotations: vi.fn() }));

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getAnnotationWithPayload: vi.fn()
}));
vi.mock('../useUpdateAnnotationsMutation/useUpdateAnnotationsMutation', () => ({
    useUpdateAnnotationsMutation: ({ getCollectionId }: { getCollectionId: () => string }) => ({
        updateAnnotations: (inputs: unknown) => updateAnnotations(inputs, getCollectionId())
    })
}));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

const UPDATE = { annotation_id: 'annotation-1', collection_id: 'collection-1' };

const keyOf = (annotationId: string) =>
    getAnnotationWithPayloadQueryKey({ path: { sample_id: annotationId } });

const setup = () => {
    const params = $state({ collectionId: 'collection-1', annotationId: 'annotation-1' });
    const queryClient = new QueryClient();
    const invalidate = vi.spyOn(queryClient, 'invalidateQueries');
    let hook!: ReturnType<typeof useAnnotationDetails>;
    render(QueryHarness, {
        queryClient,
        setup: () => (hook = useAnnotationDetails(() => ({ ...params })))
    });
    return { params, hook, invalidate };
};

describe('useAnnotationDetails', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        updateAnnotations.mockResolvedValue(undefined);
        vi.mocked(getAnnotationWithPayload).mockImplementation((async ({ path }) => ({
            data: { annotation: { sample_id: path.sample_id } }
        })) as typeof getAnnotationWithPayload);
    });

    it('loads and refetches the new annotation when the params change in place', async () => {
        const { params, hook, invalidate } = setup();
        const shownId = () => hook.annotation.data?.annotation.sample_id;
        await waitFor(() => expect(shownId()).toBe('annotation-1'));

        params.annotationId = 'annotation-2';
        await waitFor(() => expect(shownId()).toBe('annotation-2'));
        hook.refetch();

        expect(invalidate).toHaveBeenCalledWith({ queryKey: keyOf('annotation-2') });
        expect(invalidate).not.toHaveBeenCalledWith({ queryKey: keyOf('annotation-1') });
    });

    it('refreshes the updated annotation when another one is open at the end', async () => {
        const { params, hook, invalidate } = setup();

        const pending = hook.updateAnnotation(UPDATE);
        params.collectionId = 'collection-2';
        params.annotationId = 'annotation-2';
        await pending;

        expect(updateAnnotations).toHaveBeenCalledWith([UPDATE], 'collection-1');
        expect(invalidate).toHaveBeenCalledWith({ queryKey: keyOf('annotation-1') });
        expect(invalidate).not.toHaveBeenCalledWith({ queryKey: keyOf('annotation-2') });
        expect(toast.success).toHaveBeenCalledOnce();
    });

    it('reports a failed update and refreshes nothing', async () => {
        updateAnnotations.mockRejectedValue(new Error('boom'));
        const { hook, invalidate } = setup();

        await hook.updateAnnotation(UPDATE);

        expect(toast.error).toHaveBeenCalledWith('Failed to update annotation:boom');
        expect(invalidate).not.toHaveBeenCalled();
    });
});
