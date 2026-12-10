import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { vi } from 'vitest';
import { writable } from 'svelte/store';
import { QueryClient } from '@tanstack/svelte-query';
import {
    createImagesInfiniteOptions,
    type ImagesInfiniteParams
} from '$lib/hooks/useImagesInfinite';
import { useInvalidateAnnotationGridQueries } from '$lib/hooks/useInvalidateAnnotationGridQueries';
import StudioSamplingWizard from './SamplingWizardHarness.test.svelte';

const {
    createSampling,
    createTag,
    addSampleIdsToTagId,
    readImages,
    loadTags,
    previewSampling,
    clearSelectAllSnapshot,
    setAllSelectedSampleIds,
    trackEvent
} = vi.hoisted(() => ({
    createSampling: vi.fn(),
    createTag: vi.fn(),
    addSampleIdsToTagId: vi.fn(),
    readImages: vi.fn(),
    loadTags: vi.fn(),
    previewSampling: vi.fn(),
    clearSelectAllSnapshot: vi.fn(),
    setAllSelectedSampleIds: vi.fn(),
    trackEvent: vi.fn()
}));
vi.mock('$lib/api/lightly_studio_local/sdk.gen', () => ({
    previewSampling,
    createSampling,
    createTag,
    addSampleIdsToTagId,
    readImages
}));
const selectedSampleIdsByCollection = writable<Record<string, Set<string>>>({});
vi.mock('$lib/hooks', () => ({
    useGlobalStorage: () => ({
        clearSelectAllSnapshot,
        setAllSelectedSampleIds,
        selectedSampleIdsByCollection
    }),
    useInvalidateAnnotationGridQueries,
    useTags: () => ({ loadTags }),
    usePostHog: () => ({ trackEvent })
}));
const collectionId = 'c';
const props = {
    collectionId,
    client: new QueryClient(),
    viewParams: { collection_id: collectionId, mode: 'normal' as const },
    onClose: vi.fn()
};
const preview = () => screen.getByRole('button', { name: 'Preview' });
function publishCount(view: ImagesInfiniteParams, count: number) {
    props.client.setQueryData(createImagesInfiniteOptions(view).queryKey, {
        pages: [{ data: [], total_count: count }],
        pageParams: [0]
    });
}
beforeEach(() => {
    vi.resetAllMocks();
    selectedSampleIdsByCollection.set({});
    setAllSelectedSampleIds.mockImplementation((id, ids) => {
        selectedSampleIdsByCollection.update((all) => ({ ...all, [id]: ids }));
    });
    props.client.clear();
    publishCount(props.viewParams, 4);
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
    expect(screen.getByRole('radio', { name: 'Select a diverse subset' })).toBeChecked();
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
        collection_id: collectionId,
        scope: 'current_view',
        goal: 'diverse',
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

async function previewTwo() {
    previewSampling.mockResolvedValue({ data: ['a', 'b'] });
    createTag.mockResolvedValue({ data: { tag_id: 'batch' } });
    addSampleIdsToTagId.mockResolvedValue({ data: true });
    const panel = render(StudioSamplingWizard, props);
    await fireEvent.input(screen.getByRole('spinbutton'), { target: { value: '2' } });
    await fireEvent.click(preview());
    await screen.findByText('2 images selected in the grid.');
    return panel;
}
const saveButton = () => screen.getByRole('button', { name: 'Save tag' });
const nameTag = (value: string) =>
    fireEvent.input(screen.getByLabelText('Result tag'), { target: { value } });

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
    expect(createTag).toHaveBeenCalledWith(expect.objectContaining({ body: { name: 'Batch 1' } }));
    expect(addSampleIdsToTagId).toHaveBeenCalledWith(
        expect.objectContaining({
            path: { collection_id: 'c', tag_id: 'batch' },
            body: { sample_ids: ['a', 'b'] }
        })
    );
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
        addSampleIdsToTagId.mockImplementation(async ({ body }) => {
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

it('keeps a conflicting tag intact and retries a partial save on the newly created tag', async () => {
    await previewTwo();
    createTag.mockResolvedValueOnce({ response: { status: 409 } });
    await nameTag('Existing');
    await fireEvent.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('already exists');
    expect(addSampleIdsToTagId).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Result tag')).toBeEnabled();
    await nameTag('Batch 1');
    addSampleIdsToTagId.mockRejectedValueOnce(new Error('offline'));
    await fireEvent.click(saveButton());
    await screen.findByText(/tag was created/i);
    expect(screen.getByLabelText('Result tag')).toBeDisabled();
    expect(screen.getByRole('spinbutton')).toBeDisabled();
    expect(preview()).toBeDisabled();
    await fireEvent.click(preview());
    expect(previewSampling).toHaveBeenCalledTimes(1);
    expect(loadTags).not.toHaveBeenCalled();
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 images to Batch 1.');
    expect(createTag).toHaveBeenCalledTimes(2);
    expect(addSampleIdsToTagId.mock.calls[0]).toEqual(addSampleIdsToTagId.mock.calls[1]);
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

it('samples the new count directly when editing a completed preview', async () => {
    await previewTwo();
    await nameTag('Revised');
    await fireEvent.input(screen.getByRole('spinbutton'), { target: { value: '3' } });
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 3, n_samples_without_embedding: 0 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 3 images to Revised.');
    expect(createSampling.mock.calls[0][0].body.n_samples_to_select).toBe(3);
    expect(createTag).not.toHaveBeenCalled();
    expect(addSampleIdsToTagId).not.toHaveBeenCalled();
    expect(previewSampling).toHaveBeenCalledTimes(1);
});

it('saves directly from the filtered view and reports actual selected and skipped counts', async () => {
    const viewParams = {
        ...props.viewParams,
        filters: { tag_ids: ['source'] },
        text_embedding: [1, 0]
    };
    publishCount(viewParams, 5);
    render(StudioSamplingWizard, { ...props, viewParams });
    await nameTag('  Batch 1  ');
    await fireEvent.input(screen.getByRole('spinbutton'), { target: { value: '4' } });
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 1, n_samples_without_embedding: 3 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 1 image to Batch 1.');
    await screen.findByText('3 images skipped because of missing embeddings.');
    expect(createSampling).toHaveBeenCalledWith(
        expect.objectContaining({
            path: { collection_id: collectionId },
            body: expect.objectContaining({
                sampling_result_tag_name: 'Batch 1',
                n_samples_to_select: 4,
                strategies: [
                    { strategy_name: 'diversity', strength: 1, embedding_model_name: null }
                ],
                metadata_computations: [],
                similarity_search: true,
                filter: expect.objectContaining({
                    sample_filter: expect.objectContaining({ tag_ids: ['source'] })
                })
            })
        })
    );
    expect(previewSampling).not.toHaveBeenCalled();
    expect(createTag).not.toHaveBeenCalled();
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
    expect(saveButton()).toBeDisabled();
    expect(loadTags).toHaveBeenCalledOnce();
    const properties = {
        collection_id: collectionId,
        strategies: ['diversity'],
        n_samples: 4,
        filtered_sample_count: 5,
        trigger: 'sampling_panel'
    };
    expect(trackEvent.mock.calls).toEqual([
        ['sampling_submitted', properties],
        ['sampling_triggered', { ...properties, success: true, error_message: null }]
    ]);
});

it('clears obsolete feedback when switching between preview and direct save', async () => {
    render(StudioSamplingWizard, props);
    previewSampling.mockRejectedValue(new Error('Preview unavailable'));
    await fireEvent.click(preview());
    await screen.findByText('Preview unavailable');
    await nameTag('Batch 1');
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 4, n_samples_without_embedding: 0 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 4 images to Batch 1.');
    expect(screen.queryByRole('alert')).toBeNull();
    await fireEvent.click(preview());
    await screen.findByText('Preview unavailable');
    expect(screen.queryByText('Saved 4 images to Batch 1.')).toBeNull();
});

it('retains the name for retry after an error or an empty sampling result', async () => {
    render(StudioSamplingWizard, props);
    await nameTag('Retry');
    createSampling
        .mockRejectedValueOnce(new Error('Sampling unavailable'))
        .mockResolvedValueOnce({ data: { n_samples_selected: 0, n_samples_without_embedding: 4 } })
        .mockResolvedValueOnce({ data: { n_samples_selected: 4, n_samples_without_embedding: 0 } });
    await fireEvent.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('Sampling unavailable');
    expect(trackEvent).toHaveBeenCalledWith(
        'sampling_triggered',
        expect.objectContaining({ success: false })
    );
    await fireEvent.click(saveButton());
    await screen.findByText('No images selected. No tag was created.');
    await screen.findByText('4 images skipped because of missing embeddings.');
    expect(loadTags).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Result tag')).toHaveValue('Retry');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 4 images to Retry.');
    expect(createSampling).toHaveBeenCalledTimes(3);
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
    expect(createTag).toHaveBeenCalledTimes(1);
    expect(addSampleIdsToTagId).toHaveBeenCalledTimes(1);
});

it('keeps the form available after tag creation fails', async () => {
    const { rerender } = await previewTwo();
    createTag.mockResolvedValueOnce({ response: { status: 500 } });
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
    expect(saveButton()).toBeDisabled();
});
