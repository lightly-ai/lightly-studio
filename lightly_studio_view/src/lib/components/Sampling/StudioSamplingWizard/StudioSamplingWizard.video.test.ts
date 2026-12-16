import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    collectionId,
    preview,
    nameTag,
    saveButton,
    createTag,
    addSampleIdsToTagId,
    getAllVideos,
    previewSampling,
    trackEvent,
    getMetadataInfo,
    previewTwo
} from './tests/setupTests';
import { videoGridOptions } from '$lib/hooks/useVideos';

const viewParams = {
    collection_id: collectionId,
    mode: 'video' as const,
    filter: { sample_filter: { tag_ids: ['source'] } },
    text_embedding: [1, 0]
};

function renderVideos() {
    props.client.setQueryData(videoGridOptions(viewParams).queryKey, {
        pages: [{ data: [], total_count: 45 }],
        pageParams: [0]
    });
    return render(StudioSamplingWizard, { ...props, viewParams });
}

it('counts video matches within a new selection and saves the original preview once', async () => {
    previewSampling.mockResolvedValue({ data: ['a', 'b'] });
    createTag.mockResolvedValue({ data: { tag_id: 'saved' } });
    addSampleIdsToTagId.mockResolvedValue({ data: true });
    const panel = renderVideos();
    expect(screen.getByText('45 videos in the current view.')).toBeVisible();
    await fireEvent.input(screen.getByLabelText('Number of videos'), { target: { value: '2' } });
    await fireEvent.click(preview());
    await screen.findByText('2 videos selected in the grid.');
    expect(getAllVideos).not.toHaveBeenCalled();
    getAllVideos.mockResolvedValue({ data: { total_count: 1 } });
    const filter = { sample_filter: { sample_ids: ['a', 'c'] } };
    await panel.rerender({ ...props, viewParams: { ...viewParams, filter } });
    await screen.findByText('1 of 2 previewed videos match the current view.');
    expect(getAllVideos.mock.lastCall![0].body).toEqual({
        filter: { sample_filter: { sample_ids: ['a'] } },
        text_embedding: [1, 0]
    });
    await nameTag('Videos');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 videos to Videos.');
    expect(addSampleIdsToTagId.mock.lastCall![0].body.sample_ids).toEqual(['a', 'b']);
    expect(previewSampling).toHaveBeenCalledTimes(1);
    expect(trackEvent).toHaveBeenCalledWith(
        'samples_tagged',
        expect.objectContaining({
            grid_type: 'videos',
            sample_count: 2
        })
    );
});

it('excludes image-only strategies from presets and Advanced', async () => {
    renderVideos();
    expect(screen.queryByText('Annotated objects')).toBeNull();
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    expect(screen.getByRole('button', { name: /Find more like/ })).toBeDisabled();
    await fireEvent.click(screen.getByRole('button', { name: 'Advanced' }));
    await fireEvent.keyDown(await screen.findByTestId('add-strategy-button'), { key: 'Enter' });
    for (const type of ['similarity', 'subpart_diversity']) {
        expect(await screen.findByTestId('add-strategy-' + type)).toHaveAttribute('data-disabled');
    }
});

it('checks missing numeric values within the filtered videos', async () => {
    getMetadataInfo.mockResolvedValue({ data: [{ name: 'score', type: 'float' }] });
    getAllVideos.mockResolvedValue({ data: { total_count: 1 } });
    renderVideos();
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    const numeric = screen.getByRole('button', { name: /Select by a numeric value/ });
    await waitFor(() => expect(numeric).toBeEnabled());
    await fireEvent.click(numeric);
    await screen.findByText(/Some videos in this view have no value for score/);
    expect(getAllVideos.mock.lastCall![0].body.filter.sample_filter).toEqual({
        tag_ids: ['source'],
        metadata_filters: [{ key: 'score', op: 'in', value: [null] }]
    });
    expect(preview()).toBeDisabled();
    await nameTag('Scores');
    expect(saveButton()).toBeDisabled();
});

it('drops an image preview when the grid switches to a video collection', async () => {
    const panel = await previewTwo();
    const videos = { ...viewParams, collection_id: 'videos' };
    props.client.setQueryData(videoGridOptions(videos).queryKey, {
        pages: [{ data: [], total_count: 7 }],
        pageParams: [0]
    });
    await panel.rerender({ ...props, collectionId: 'videos', viewParams: videos });
    expect(screen.queryByText(/Save all .* previewed/)).toBeNull();
    expect(screen.getByText('7 videos in the current view.')).toBeVisible();
    await fireEvent.click(preview());
    await screen.findByText('2 videos selected in the grid.');
    expect(previewSampling.mock.lastCall![0]).toMatchObject({
        path: { collection_id: 'videos' },
        body: { filter: { filter_type: 'video', ...videos.filter }, similarity_search: true }
    });
});
