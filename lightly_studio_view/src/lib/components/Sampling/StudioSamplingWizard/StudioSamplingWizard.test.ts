import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { vi } from 'vitest';
import { writable } from 'svelte/store';
import { QueryClient } from '@tanstack/svelte-query';
import {
    createImagesInfiniteOptions,
    type ImagesInfiniteParams
} from '$lib/hooks/useImagesInfinite';
import StudioSamplingWizard from './SamplingWizardHarness.test.svelte';

const { previewSampling, clearSelectAllSnapshot, setAllSelectedSampleIds, trackEvent } = vi.hoisted(
    () => ({
        previewSampling: vi.fn(),
        clearSelectAllSnapshot: vi.fn(),
        setAllSelectedSampleIds: vi.fn(),
        trackEvent: vi.fn()
    })
);
vi.mock('$lib/api/lightly_studio_local/sdk.gen', () => ({ previewSampling }));
const selectedSampleIdsByCollection = writable<Record<string, Set<string>>>({});
vi.mock('$lib/hooks', () => ({
    useGlobalStorage: () => ({
        clearSelectAllSnapshot,
        setAllSelectedSampleIds,
        selectedSampleIdsByCollection
    }),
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
    await fireEvent.input(input, { target: { value: '2' } });
    await fireEvent.click(preview());
    await screen.findByRole('status');
    expect(previewSampling).toHaveBeenCalledWith(
        expect.objectContaining({
            path: { collection_id: collectionId },
            body: {
                n_samples_to_select: 2,
                strategies: [{ strategy_name: 'diversity' }],
                similarity_search: true,
                filter: expect.objectContaining({
                    filter_type: 'image',
                    sample_filter: expect.objectContaining({ tag_ids: ['tag'] })
                })
            }
        })
    );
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
