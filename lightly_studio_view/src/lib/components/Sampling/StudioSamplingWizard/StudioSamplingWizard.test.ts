import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import type { ImagePreviewOrder } from '$lib/contexts/ImagePreviewOrder.svelte';
import {
    StudioSamplingWizard,
    props,
    collectionId,
    preview,
    nameTag,
    previewTwo,
    saveButton,
    createTagWithSamples,
    readImages,
    loadTags,
    previewSampling,
    clearSelectAllSnapshot,
    setAllSelectedSampleIds,
    selectedSampleIdsByCollection,
    trackEvent,
    publishCount
} from './tests/setupTests';

it('prioritizes only the completed preview until its settings change or the panel closes', async () => {
    let order!: ImagePreviewOrder;
    const ids = ['b', 'c'];
    previewSampling.mockResolvedValue({ data: ids });
    publishCount({ ...props.viewParams, priority_sample_ids: ids }, 4);
    const { unmount } = render(StudioSamplingWizard, {
        ...props,
        onPreviewOrder: (value) => (order = value)
    });
    await fireEvent.click(preview());
    await waitFor(() => expect(order.idsFor(collectionId)).toEqual(ids));
    expect(order.idsFor('another')).toBeUndefined();
    selectedSampleIdsByCollection.set({});
    await nameTag('Review');
    expect(order.idsFor(collectionId)).toEqual(ids);
    await fireEvent.input(screen.getByRole('spinbutton'), { target: { value: '2' } });
    expect(order.idsFor(collectionId)).toBeUndefined();
    await fireEvent.click(preview());
    await waitFor(() => expect(order.idsFor(collectionId)).toEqual(ids));
    unmount();
    expect(order.idsFor(collectionId)).toBeUndefined();
});

it('selects the returned images in the grid and tracks the successful preview', async () => {
    previewSampling.mockResolvedValue({ data: ['a', 'b'] });
    const viewParams = {
        ...props.viewParams,
        filters: { tag_ids: ['tag'] },
        text_embedding: [0.2, 0.8]
    };
    publishCount(viewParams, 4);
    render(StudioSamplingWizard, { ...props, viewParams });
    expect(
        screen.getByRole('button', { name: 'Change goal: Select a diverse subset' })
    ).toBeVisible();
    const input = screen.getByRole('spinbutton', { name: 'Number of images' });
    expect(input).toHaveValue(4);
    expect(preview().nextElementSibling).toBe(saveButton());
    expect(saveButton()).toBeDisabled();
    await fireEvent.input(input, { target: { value: '2' } });
    await fireEvent.click(preview());
    await screen.findByRole('status');
    expect(previewSampling).toHaveBeenCalledWith(
        expect.objectContaining({
            path: { collection_id: collectionId },
            body: {
                n_samples_to_select: 2,
                strategies: [
                    { strategy_name: 'diversity', strength: 1, embedding_model_name: null }
                ],
                metadata_computations: [],
                similarity_search: true,
                filter: expect.objectContaining({
                    filter_type: 'image',
                    sample_filter: expect.objectContaining({ tag_ids: ['tag'] })
                })
            }
        })
    );
    expect(preview().nextElementSibling).toBe(saveButton());
    expect(clearSelectAllSnapshot).toHaveBeenCalledWith(collectionId);
    expect(setAllSelectedSampleIds).toHaveBeenCalledWith(collectionId, new Set(['a', 'b']));
    expect(trackEvent).toHaveBeenCalledTimes(1);
    expect(trackEvent).toHaveBeenCalledWith('sampling_preview_created', {
        has_preselection: false,
        collection_id: collectionId,
        scope: 'current_view',
        goal: 'diverse',
        strategies: ['diversity'],
        sample_count: 2
    });
    expect(screen.getByRole('status')).toHaveTextContent('2 images selected in the grid.');
    selectedSampleIdsByCollection.set({ [collectionId]: new Set(['b']) });
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('1 image selected'));
    selectedSampleIdsByCollection.set({});
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('0 images selected'));
    await fireEvent.click(screen.getByRole('button', { name: 'Close sampling wizard' }));
    expect(props.onClose).toHaveBeenCalledTimes(1);
});

it('rejects empty, fractional and out-of-range counts', async () => {
    render(StudioSamplingWizard, props);
    for (const value of ['', '0', '1.5', '5']) {
        await fireEvent.input(screen.getByRole('spinbutton'), { target: { value } });
        expect(preview()).toBeDisabled();
    }
});

it('shows lookup and embedding errors and allows retry', async () => {
    previewSampling
        .mockRejectedValueOnce(new Error('Preview unavailable'))
        .mockResolvedValueOnce({ data: [] });
    render(StudioSamplingWizard, props);
    await fireEvent.click(preview());
    expect(await screen.findByRole('alert')).toHaveTextContent('Preview unavailable');
    await fireEvent.click(preview());
    await waitFor(() =>
        expect(screen.getByRole('alert')).toHaveTextContent('No images were selected')
    );
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
    expect(trackEvent).not.toHaveBeenCalled();
});

it('ignores a pending preview when the grid filters change', async () => {
    let finish!: (value: { data: string[] }) => void;
    previewSampling.mockImplementationOnce(
        () =>
            new Promise((resolve) => {
                finish = resolve;
            })
    );
    const { rerender } = render(StudioSamplingWizard, props);
    await fireEvent.click(preview());
    expect(await screen.findByRole('button', { name: 'Previewing…' })).toBeDisabled();
    const filteredView = { ...props.viewParams, filters: { tag_ids: ['new-tag'] } };
    await rerender({ ...props, viewParams: filteredView });
    finish({ data: ['old-id'] });
    expect(preview()).toBeDisabled();
    expect(screen.getByText('Waiting for the current view…')).toBeInTheDocument();
    publishCount(filteredView, 3);
    await waitFor(() => expect(preview()).toBeEnabled());
    expect(screen.getByRole('spinbutton')).toHaveValue(3);
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
});

it('preserves a typed count and a valid in-flight preview on a grid count refresh', async () => {
    publishCount(props.viewParams, 18);
    let finish!: (value: { data: string[] }) => void;
    previewSampling.mockImplementationOnce(
        () =>
            new Promise((resolve) => {
                finish = resolve;
            })
    );
    render(StudioSamplingWizard, props);
    const input = screen.getByRole('spinbutton');
    expect(input).toHaveValue(8);
    await fireEvent.input(input, { target: { value: '4' } });
    await fireEvent.click(preview());
    await screen.findByRole('button', { name: 'Previewing…' });
    publishCount(props.viewParams, 12);
    await screen.findByText('12 images in the current view.');
    expect(input).toHaveValue(4);
    finish({ data: ['a', 'b', 'c', 'd'] });
    await screen.findByRole('status');
    expect(setAllSelectedSampleIds).toHaveBeenCalledWith(
        collectionId,
        new Set(['a', 'b', 'c', 'd'])
    );
    publishCount(props.viewParams, 3);
    await waitFor(() => expect(preview()).toBeDisabled());
    expect(input).toHaveValue(4);
    await fireEvent.input(input, { target: { value: '' } });
    publishCount(props.viewParams, 18);
    await screen.findByText('18 images in the current view.');
    expect(input).toHaveValue(null);
    expect(preview()).toBeDisabled();
});

it('saves the completed preview after the view and grid selection change', async () => {
    const { rerender } = await previewTwo();
    await rerender({ ...props, viewParams: { ...props.viewParams } });
    expect(readImages).not.toHaveBeenCalled();
    await nameTag('   ');
    expect(saveButton()).toBeDisabled();
    selectedSampleIdsByCollection.set({});
    const filtered = {
        ...props.viewParams,
        filters: { tag_ids: ['narrow'] },
        text_embedding: [1, 0]
    };
    readImages.mockResolvedValue({ data: { total_count: 1 } });
    await rerender({ ...props, viewParams: filtered });
    expect(
        await screen.findByText('1 of 2 previewed images match the current view.')
    ).toBeVisible();
    expect(readImages).toHaveBeenCalledWith(
        expect.objectContaining({
            body: expect.objectContaining({
                sample_ids: ['a', 'b'],
                text_embedding: [1, 0],
                filters: expect.objectContaining({
                    sample_filter: expect.objectContaining({ tag_ids: ['narrow'] })
                })
            })
        })
    );
    await nameTag(' Batch 1 ');
    await fireEvent.click(saveButton());
    expect(await screen.findByText('Saved 2 images to Batch 1.')).toBeVisible();
    expect(createTagWithSamples).toHaveBeenCalledWith({
        path: { collection_id: 'c' },
        body: { name: 'Batch 1', sample_ids: ['a', 'b'] }
    });
    expect(loadTags).toHaveBeenCalledTimes(1);
    expect(previewSampling).toHaveBeenCalledTimes(1);
});

it.each(['loaded', 'pending'] as const)(
    'refreshes a %s match count after saving the tag used by the current view',
    async (initialCount) => {
        const { rerender } = await previewTwo();
        const tagName = 'Batch 1';
        const tagged = new Set<string>();
        readImages.mockImplementation(async ({ body }) => ({
            data: { total_count: body.sample_ids.filter((id: string) => tagged.has(id)).length }
        }));
        const firstCount = Promise.withResolvers<{ data: { total_count: number } }>();
        if (initialCount === 'pending') readImages.mockReturnValueOnce(firstCount.promise);
        createTagWithSamples.mockImplementation(async ({ body }) => {
            for (const id of body.sample_ids) tagged.add(id);
            return { data: true };
        });
        const viewParams: ImagesInfiniteParams = {
            ...props.viewParams,
            query_expr: {
                match_expr: {
                    type: 'tags_contains_expr',
                    field: { table: 'image', name: 'tags' },
                    tag_name: tagName
                }
            }
        };
        await rerender({ ...props, viewParams });
        if (initialCount === 'loaded') {
            await screen.findByText('0 of 2 previewed images match the current view.');
        } else {
            await waitFor(() => expect(readImages).toHaveBeenCalledTimes(1));
        }
        await nameTag(tagName);
        await fireEvent.click(saveButton());
        await screen.findByText('Saved 2 images to Batch 1.');
        firstCount.resolve({ data: { total_count: 0 } });
        await screen.findByText('2 of 2 previewed images match the current view.');
        expect([...tagged]).toEqual(['a', 'b']);
    }
);

it('keeps a conflicting tag intact and saves the same preview under a new name', async () => {
    await previewTwo();
    createTagWithSamples.mockResolvedValueOnce({ response: { status: 409 } });
    await nameTag('Existing');
    await fireEvent.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('already exists');
    expect(screen.getByLabelText('Result tag')).toBeEnabled();
    await nameTag('Batch 1');
    expect(loadTags).not.toHaveBeenCalled();
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 images to Batch 1.');
    expect(createTagWithSamples).toHaveBeenCalledTimes(2);
    expect(createTagWithSamples.mock.lastCall![0].body).toEqual({
        name: 'Batch 1',
        sample_ids: ['a', 'b']
    });
    expect(trackEvent.mock.calls.filter(([event]) => event === 'samples_tagged')).toEqual([
        [
            'samples_tagged',
            {
                collection_id: collectionId,
                grid_type: 'images',
                sample_count: 2,
                is_new_tag: true,
                trigger: 'sampling_preview'
            }
        ]
    ]);
    expect(screen.getByLabelText('Result tag')).toBeEnabled();
    expect(saveButton()).toBeDisabled();
    expect(screen.getByRole('spinbutton')).toBeEnabled();
    expect(preview()).toBeEnabled();
});

it('restricts the match count to the overlap with classifier membership', async () => {
    const { rerender } = await previewTwo();
    const classifier = { collection_id: collectionId, mode: 'classifier' as const };
    await rerender({ ...props, viewParams: classifier });
    expect(readImages).not.toHaveBeenCalled();
    const membership = (positiveSampleIds: string[]) => ({
        ...classifier,
        classifierSamples: { positiveSampleIds, negativeSampleIds: [] }
    });
    await rerender({ ...props, viewParams: membership(['outside']) });
    await screen.findByText('0 of 2 previewed images match the current view.');
    expect(readImages).not.toHaveBeenCalled();
    readImages.mockResolvedValue({ data: { total_count: 1 } });
    await rerender({ ...props, viewParams: membership(['outside', 'b']) });
    await screen.findByText('1 of 2 previewed images match the current view.');
    expect(readImages).toHaveBeenCalledWith(
        expect.objectContaining({
            body: expect.objectContaining({ sample_ids: ['b'] })
        })
    );
});

it('ignores a second submit while the first save is pending', async () => {
    await previewTwo();
    await nameTag('Batch 1');
    const form = saveButton().closest('form')!;
    form.dispatchEvent(new Event('submit', { cancelable: true }));
    form.dispatchEvent(new Event('submit', { cancelable: true }));
    await screen.findByText('Saved 2 images to Batch 1.');
    expect(createTagWithSamples).toHaveBeenCalledTimes(1);
});

it('keeps the form available after tag creation fails', async () => {
    const { rerender } = await previewTwo();
    createTagWithSamples.mockResolvedValueOnce({ response: { status: 500 } });
    await nameTag('Batch 1');
    await fireEvent.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not create the tag');
    expect(saveButton()).toBeEnabled();
    await rerender({
        ...props,
        collectionId: 'other',
        viewParams: { collection_id: 'other', mode: 'normal' }
    });
    expect(screen.getByLabelText('Result tag')).toHaveValue('');
    expect(screen.queryByText('Save all 2 previewed images.')).not.toBeInTheDocument();
    expect(screen.getByText('Save a new tag by sampling the current view.')).toBeVisible();
    expect(saveButton()).toBeDisabled();
});
