import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { vi } from 'vitest';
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
vi.mock('$lib/hooks', () => ({
    useGlobalStorage: () => ({ clearSelectAllSnapshot, setAllSelectedSampleIds }),
    usePostHog: () => ({ trackEvent })
}));
const collectionId = 'c';
const props = {
    collectionId,
    available: 4,
    viewParams: { collection_id: collectionId, mode: 'normal' as const },
    onClose: vi.fn()
};
const preview = () => screen.getByRole('button', { name: 'Preview' });
beforeEach(() => vi.resetAllMocks());

it('selects the returned images in the grid and tracks the successful preview', async () => {
    previewSampling.mockResolvedValue({ data: ['a', 'b'] });
    render(StudioSamplingWizard, {
        ...props,
        viewParams: {
            ...props.viewParams,
            filters: { tag_ids: ['tag'] },
            text_embedding: [0.2, 0.8]
        }
    });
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
    await rerender({
        ...props,
        viewParams: { ...props.viewParams, filters: { tag_ids: ['new-tag'] } }
    });
    finish({ data: ['old-id'] });
    await waitFor(() => expect(preview()).toBeEnabled());
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
});
