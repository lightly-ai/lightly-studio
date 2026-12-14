import { fireEvent, render, screen, within, waitFor } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    preview,
    nameTag,
    saveButton,
    createSampling,
    previewSampling,
    previewTwo,
    trackEvent,
    getMetadataInfo,
    readImages,
    sampleTags,
    tagListLoading,
    tagListError,
    countSamplingPreselection
} from './tests/setupTests';

async function advanced() {
    await fireEvent.click(screen.getByRole('button', { name: 'Advanced' }));
    return within(await screen.findByRole('dialog', { name: 'Advanced sampling' }));
}

async function add(type: string) {
    await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
    await fireEvent.pointerUp(await screen.findByTestId('add-strategy-' + type));
}

const apply = () => screen.getByRole('button', { name: 'Apply' });

it('discards edits on cancel and keeps the preview when a draft is unchanged', async () => {
    await previewTwo();
    const draft = await advanced();
    await fireEvent.input(draft.getByLabelText('Strength'), { target: { value: '2' } });
    await fireEvent.click(draft.getByText('Cancel'));
    const reopened = await advanced();
    const strength = reopened.getByLabelText('Strength');
    expect(strength).toHaveValue(1);
    expect(strength).toHaveAttribute('step', '0.1');
    await fireEvent.input(strength, { target: { value: '0' } });
    await fireEvent.input(strength, { target: { value: '1' } });
    await fireEvent.click(apply());
    expect(
        screen.getByRole('button', { name: 'Change goal: Select a diverse subset' })
    ).toBeVisible();
    expect(screen.getByText('Save all 2 previewed images.')).toBeVisible();
});

it('disables empty, invalid and duplicate strategies', async () => {
    render(StudioSamplingWizard, props);
    const draft = await advanced();
    expect(draft.getByRole('button', { name: 'Duplicate strategy' })).toBeDisabled();
    await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
    expect(await screen.findByTestId('add-strategy-diversity')).toHaveAttribute('data-disabled');
    await fireEvent.pointerUp(screen.getByTestId('add-strategy-deduplication'));
    expect(
        draft
            .getAllByRole('button', { name: 'Duplicate strategy' })
            .every((button) => button.hasAttribute('disabled'))
    ).toBe(true);
    await fireEvent.input(draft.getByLabelText('Minimum Distance'), { target: { value: '-1' } });
    expect(apply()).toBeDisabled();
    for (const button of draft.getAllByRole('button', { name: 'Remove strategy' }))
        await fireEvent.click(button);
    expect(apply()).toBeDisabled();
    await add('similarity');
    expect(apply()).toBeDisabled();
});

it('uses the edited strategies for direct save and preview and restores the preset on goal change', async () => {
    await previewTwo();
    const draft = await advanced();
    expect(trackEvent).toHaveBeenCalledWith('sampling_dialog_opened', {
        collection_id: 'c',
        filtered_sample_count: 4,
        trigger: 'sampling_panel'
    });
    const strength = draft.getByLabelText('Strength');
    await fireEvent.input(strength, { target: { value: '' } });
    expect(apply()).toBeDisabled();
    await fireEvent.input(strength, { target: { value: '0' } });
    await add('typicality');
    await fireEvent.input(draft.getAllByLabelText('Strength')[1], { target: { value: '-0.5' } });
    await fireEvent.click(apply());
    expect(screen.queryByText('Save all 2 previewed images.')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Change goal: Custom combination' })).toBeVisible();
    expect(trackEvent).toHaveBeenCalledWith('sampling_combination_applied', {
        collection_id: 'c',
        strategy_count: 2
    });
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 2, n_samples_without_embedding: 0 }
    });
    await nameTag('Custom');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 images to Custom.');
    const { sampling_result_tag_name, require_new_tag, ...body } =
        createSampling.mock.lastCall![0].body;
    expect(require_new_tag).toBeUndefined();
    expect(sampling_result_tag_name).toBe('Custom');
    expect(body.strategies).toMatchObject([
        { strategy_name: 'diversity', strength: 0 },
        { strategy_name: 'weights', strength: -0.5 }
    ]);
    expect(body.metadata_computations).toEqual([
        { kind: 'typicality', metadata_name: body.strategies[1].metadata_key }
    ]);
    await fireEvent.click(preview());
    await screen.findByText('Save all 2 previewed images.');
    expect(previewSampling.mock.lastCall![0].body).toEqual(body);
    expect(trackEvent).toHaveBeenCalledWith(
        'sampling_preview_created',
        expect.objectContaining({ goal: 'custom' })
    );
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Select a diverse subset/ }));
    expect(screen.getByText('Scenes')).toBeVisible();
});

it('converts additional images to a total maximum and back with a retained tag', async () => {
    const pending = Promise.withResolvers<{
        data: { available: number; outside_filter: number; retained: number };
    }>();
    countSamplingPreselection.mockReturnValue(pending.promise);
    render(StudioSamplingWizard, props);
    await fireEvent.click(screen.getByRole('checkbox'));
    await fireEvent.keyDown(screen.getByRole('button', { name: 'Selection to extend' }), {
        key: 'Enter'
    });
    await fireEvent.pointerUp(await screen.findByRole('option', { name: 'Keepers' }));
    await advanced();
    await add('deduplication');
    expect(apply()).toBeDisabled();
    pending.resolve({ data: { available: 2, outside_filter: 0, retained: 2 } });
    await waitFor(() => expect(apply()).toBeEnabled());
    await fireEvent.click(apply());
    const cap = screen.getByRole('spinbutton', { name: 'Maximum images to keep' });
    expect(cap).toHaveValue(4);
    await fireEvent.input(cap, { target: { value: '3' } });
    previewSampling.mockResolvedValue({ data: ['a', 'b', 'c'] });
    await fireEvent.click(preview());
    await screen.findByText('Save all 3 previewed images.');
    expect(previewSampling.mock.lastCall![0].body).toMatchObject({
        preselected_tag_id: 'keepers',
        expected_preselected_count: 2,
        n_samples_to_select: 1
    });
    const draft = await advanced();
    await fireEvent.click(draft.getAllByRole('button', { name: 'Remove strategy' })[1]);
    await fireEvent.click(apply());
    expect(screen.getByRole('spinbutton', { name: 'Additional images' })).toHaveValue(1);
});

it('checks every numeric field in a combination before sampling', async () => {
    getMetadataInfo.mockResolvedValue({
        data: [
            { name: 'score', type: 'float' },
            { name: 'age', type: 'integer' }
        ]
    });
    readImages.mockImplementation(async ({ body }) => ({
        data: { total_count: body.filters.sample_filter.metadata_filters[0].key === 'age' ? 1 : 0 }
    }));
    render(StudioSamplingWizard, props);
    await advanced();
    for (const field of ['score', 'age']) {
        await add('metadata_weighting');
        await fireEvent.keyDown(screen.getAllByTestId('strategy-metadata-key-input').at(-1)!, {
            key: 'Enter'
        });
        await fireEvent.pointerUp(await screen.findByRole('option', { name: field }));
    }
    await fireEvent.click(apply());
    await screen.findByText(/no value for age/);
    expect(readImages).toHaveBeenCalledTimes(2);
    expect(preview()).toBeDisabled();
    await nameTag('Weighted');
    expect(saveButton()).toBeDisabled();
    const draft = await advanced();
    await fireEvent.click(draft.getAllByRole('button', { name: 'Remove strategy' }).at(-1)!);
    await fireEvent.click(apply());
    await waitFor(() => expect(preview()).toBeEnabled());
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Find outliers/ }));
    expect(preview()).toBeEnabled();
});

it('keeps the similarity card for an incomplete preset and checks embeddings on apply', async () => {
    countSamplingPreselection.mockResolvedValue({
        data: { available: 0, outside_filter: 1, retained: 1 }
    });
    render(StudioSamplingWizard, props);
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Find more like/ }));
    await advanced();
    expect(apply()).toBeDisabled();
    await fireEvent.keyDown(screen.getByTestId('similarity-query-tag-select'), { key: 'Enter' });
    await fireEvent.pointerUp(await screen.findByTestId('similarity-query-tag-keepers'));
    await waitFor(() => expect(apply()).toBeEnabled());
    await fireEvent.click(apply());
    await screen.findByText(/example tag with embeddings/);
    expect(preview()).toBeDisabled();
    sampleTags.set([]);
    await screen.findByText(/strategy is unavailable/);
});

it('uses a new metadata key after changing a similarity reference', async () => {
    countSamplingPreselection.mockResolvedValue({
        data: { available: 1, outside_filter: 0, retained: 1 }
    });
    render(StudioSamplingWizard, props);
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Find more like/ }));
    await fireEvent.keyDown(screen.getByRole('button', { name: 'Example tag' }), { key: 'Enter' });
    await fireEvent.pointerUp(await screen.findByRole('option', { name: 'Keepers' }));
    await waitFor(() => expect(preview()).toBeEnabled());
    previewSampling.mockResolvedValue({ data: ['a'] });
    await fireEvent.click(preview());
    await screen.findByText('Save all 1 previewed image.');
    const first = previewSampling.mock.lastCall![0].body.metadata_computations[0];
    await advanced();
    await fireEvent.keyDown(screen.getByTestId('similarity-query-tag-select'), { key: 'Enter' });
    await fireEvent.pointerUp(await screen.findByTestId('similarity-query-tag-reviewed'));
    await fireEvent.click(apply());
    await waitFor(() => expect(preview()).toBeEnabled());
    await fireEvent.click(preview());
    await screen.findByText('Save all 1 previewed image.');
    const second = previewSampling.mock.lastCall![0].body.metadata_computations[0];
    expect(second.query_tag_id).toBe('reviewed');
    expect(second.metadata_name).not.toBe(first.metadata_name);
});

it('distinguishes loading, failed and empty tags in the strategy menu', async () => {
    sampleTags.set([]);
    tagListLoading.set(true);
    render(StudioSamplingWizard, props);
    await advanced();
    await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
    const similarity = await screen.findByTestId('add-strategy-similarity');
    expect(similarity).toHaveAccessibleDescription(/Loading example tags/);
    tagListLoading.set(false);
    tagListError.set(new Error('offline'));
    await waitFor(() =>
        expect(similarity).toHaveAccessibleDescription(/Could not load example tags/)
    );
    tagListError.set(null);
    await waitFor(() => expect(similarity).toHaveAccessibleDescription(/No sample tags/));
});
