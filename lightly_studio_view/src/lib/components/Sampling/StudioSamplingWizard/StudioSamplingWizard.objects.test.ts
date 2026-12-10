import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    preview,
    nameTag,
    saveButton,
    createSampling,
    createTag,
    previewSampling,
    previewTwo,
    trackEvent,
    setSources
} from './tests/setupTests';

const boxes = {
    collection_id: 'boxes',
    name: 'Ground truth',
    annotation_types: ['object_detection']
};
const masks = {
    collection_id: 'masks',
    name: 'Predictions',
    annotation_types: ['segmentation_mask']
};
const classes = { collection_id: 'classes', name: 'Classes', annotation_types: ['classification'] };
const polygons = { collection_id: 'polygons', name: 'Outlines', annotation_types: ['polygon'] };
const objects = () => screen.getByRole('radio', { name: 'Annotated objects' });
it('defaults to scenes and enables object diversity only for croppable annotation sources', async () => {
    setSources([classes]);
    render(StudioSamplingWizard, props);
    expect(screen.getByRole('radio', { name: 'Scenes' })).toBeChecked();
    await waitFor(() => expect(props.client.isFetching()).toBe(0));
    expect(objects()).toBeDisabled();
    setSources([boxes, masks, polygons, classes]);
    await waitFor(() => expect(objects()).toBeEnabled());
    await fireEvent.click(objects());
    expect(screen.getByRole('combobox', { name: 'Annotation source' })).toHaveDisplayValue(
        'All eligible sources'
    );
    expect(screen.getByRole('option', { name: 'Ground truth' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Predictions' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'Outlines' })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: 'Classes' })).toBeNull();
});
it('previews whole images across sources and saves directly with the chosen source after a change', async () => {
    setSources([boxes, masks]);
    await previewTwo();
    await fireEvent.click(objects());
    expect(screen.queryByText('Save all 2 previewed images.')).toBeNull();
    await fireEvent.click(preview());
    await screen.findByText('Save all 2 previewed images.');
    const strategy = {
        strategy_name: 'subpart_diversity',
        annotation_source_id: null,
        embedding_model_name: null,
        strength: 1
    };
    const allSources = previewSampling.mock.lastCall![0].body;
    expect(allSources.strategies).toEqual([strategy]);
    expect(trackEvent).toHaveBeenCalledWith(
        'sampling_preview_created',
        expect.objectContaining({ strategies: ['subpart_diversity'] })
    );
    await fireEvent.change(screen.getByRole('combobox', { name: 'Annotation source' }), {
        target: { value: boxes.collection_id }
    });
    await nameTag('Objects');
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 2, n_samples_without_embedding: 0 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 images to Objects.');
    expect(createTag).not.toHaveBeenCalled();
    const { sampling_result_tag_name, ...direct } = createSampling.mock.lastCall![0].body;
    expect(sampling_result_tag_name).toBe('Objects');
    expect(direct).toEqual({
        ...allSources,
        strategies: [{ ...strategy, annotation_source_id: boxes.collection_id }]
    });
    await fireEvent.click(preview());
    await screen.findByText('Save all 2 previewed images.');
    expect(previewSampling.mock.lastCall![0].body).toEqual(direct);
});

it('discards an in-flight object preview if its source disappears', async () => {
    setSources([boxes, masks]);
    render(StudioSamplingWizard, props);
    await fireEvent.click(objects());
    const source = screen.getByRole('combobox', { name: 'Annotation source' });
    await fireEvent.change(source, { target: { value: boxes.collection_id } });
    const pending = Promise.withResolvers<{ data: string[] }>();
    previewSampling.mockReturnValue(pending.promise);
    await fireEvent.click(preview());
    await screen.findByRole('button', { name: 'Previewing…' });
    setSources([{ ...boxes, name: 'Renamed' }, classes]);
    await waitFor(() => expect(source).toHaveDisplayValue('Renamed'));
    expect(previewSampling.mock.lastCall![0].signal.aborted).toBe(false);
    setSources([masks]);
    await waitFor(() => expect(previewSampling.mock.lastCall![0].signal.aborted).toBe(true));
    pending.resolve({ data: ['old-image'] });
    expect(source).toHaveDisplayValue('Source unavailable');
    expect(preview()).toBeDisabled();
    await fireEvent.change(source, { target: { value: '' } });
    expect(preview()).toBeEnabled();
    await fireEvent.click(screen.getByRole('radio', { name: 'Scenes' }));
    expect(screen.queryByRole('combobox', { name: 'Annotation source' })).toBeNull();
    expect(trackEvent).not.toHaveBeenCalled();
});
