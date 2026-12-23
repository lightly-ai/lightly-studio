import { ApiError } from '#lib/api/ApiError.ts';
import { fireEvent, render, screen } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    collectionId,
    preview,
    nameTag,
    previewTwo,
    saveButton,
    createSampling,
    createTagWithSamples,
    loadTags,
    previewSampling,
    setAllSelectedSampleIds,
    trackEvent,
    publishCount
} from './tests/StudioSamplingWizard.testHelpers';

it('discards an empty preview and keeps the tag name available for a direct save', async () => {
    render(StudioSamplingWizard, props);
    await nameTag('Retry');
    previewSampling.mockResolvedValueOnce({ data: [] });
    await fireEvent.click(preview());
    await screen.findByText(/No images were selected/);
    createSampling
        .mockResolvedValueOnce({ data: { n_samples_selected: 0, n_samples_without_embedding: 4 } })
        .mockResolvedValueOnce({ data: { n_samples_selected: 4, n_samples_without_embedding: 0 } });
    await fireEvent.click(saveButton());
    await screen.findByText('No images selected. No tag was created.');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 4 images to Retry.');
    expect(createTagWithSamples).not.toHaveBeenCalled();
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
    expect(screen.getByLabelText('Result tag')).toHaveValue('');
    await fireEvent.click(preview());
    await screen.findByText('2 images in preview');
    expect(saveButton()).toBeDisabled();
    expect(createSampling.mock.calls[0][0].body.n_samples_to_select).toBe(3);
    expect(createTagWithSamples).not.toHaveBeenCalled();
    expect(previewSampling).toHaveBeenCalledTimes(2);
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
    expect(createTagWithSamples).not.toHaveBeenCalled();
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
    expect(saveButton()).toBeDisabled();
    expect(loadTags).toHaveBeenCalledTimes(1);
    const properties = {
        has_preselection: false,
        collection_id: collectionId,
        strategies: ['diversity'],
        goal: 'diverse',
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
        .mockRejectedValueOnce(new ApiError('Sampling unavailable', 503))
        .mockResolvedValueOnce({ data: { n_samples_selected: 0, n_samples_without_embedding: 4 } })
        .mockResolvedValueOnce({ data: { n_samples_selected: 4, n_samples_without_embedding: 0 } });
    await fireEvent.click(saveButton());
    expect(await screen.findByRole('alert')).toHaveTextContent('Sampling unavailable');
    expect(trackEvent).toHaveBeenCalledWith(
        'sampling_triggered',
        expect.objectContaining({ success: false, error_message: 'HTTP 503' })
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
