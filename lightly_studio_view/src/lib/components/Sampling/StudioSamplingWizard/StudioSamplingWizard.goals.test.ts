import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    preview,
    nameTag,
    saveButton,
    createSampling,
    previewSampling,
    trackEvent,
    setAllSelectedSampleIds,
    selectedSampleIdsByCollection,
    previewTwo,
    createTagWithSamples
} from './tests/setupTests';

const picker = () => screen.getByRole('button', { name: /Change goal/ });
async function choose(title: string) {
    await fireEvent.click(picker());
    await fireEvent.click(screen.getByRole('button', { name: new RegExp('^' + title) }));
}

it('shows the default goal and explains why the combined preset is unavailable', async () => {
    render(StudioSamplingWizard, props);
    expect(picker()).toHaveTextContent('Select a diverse subset');
    await fireEvent.click(picker());
    expect(screen.getByRole('button', { name: /Diverse and representative/ })).toBeDisabled();
    expect(screen.getByText('Unavailable while preset weights are being evaluated.')).toBeVisible();
    expect(screen.getByRole('button', { name: /Remove near-duplicates/ })).toBeEnabled();
});

it.each([
    ['Select typical examples', 'typical', 1],
    ['Find outliers', 'outliers', -1]
] as const)(
    'uses the same weights and metadata for %s on save and preview',
    async (title, goal, strength) => {
        render(StudioSamplingWizard, props);
        await choose(title);
        await nameTag('Examples');
        createSampling.mockResolvedValue({
            data: { n_samples_selected: 2, n_samples_without_embedding: 0 }
        });
        await fireEvent.click(saveButton());
        await screen.findByText('Saved 2 images to Examples.');
        expect(trackEvent).toHaveBeenCalledWith(
            'sampling_submitted',
            expect.objectContaining({ goal })
        );
        expect(trackEvent).toHaveBeenCalledWith(
            'sampling_triggered',
            expect.objectContaining({ goal, success: true })
        );
        const { sampling_result_tag_name, ...direct } = createSampling.mock.calls[0][0].body;
        expect(sampling_result_tag_name).toBe('Examples');
        const key = direct.strategies[0].metadata_key;
        expect(key).toMatch(/^typicality-/);
        expect(direct.strategies).toEqual([
            { strategy_name: 'weights', metadata_key: key, strength }
        ]);
        expect(direct.metadata_computations).toEqual([{ kind: 'typicality', metadata_name: key }]);
        previewSampling.mockResolvedValue({ data: ['a', 'b'] });
        await fireEvent.click(preview());
        await screen.findByText('2 images selected in the grid.');
        expect(previewSampling.mock.calls[0][0].body).toEqual(direct);
        expect(trackEvent).toHaveBeenCalledWith(
            'sampling_preview_created',
            expect.objectContaining({ goal })
        );
    }
);

it('discards a completed preview on a goal change and keeps the draft name', async () => {
    await previewTwo();
    await nameTag('Outliers');
    selectedSampleIdsByCollection.set({ [props.collectionId]: new Set(['manually-selected']) });
    setAllSelectedSampleIds.mockClear();
    await choose('Find outliers');
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
    expect(screen.getByLabelText('Result tag')).toHaveValue('Outliers');
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 1, n_samples_without_embedding: 0 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 1 image to Outliers.');
    expect(createTagWithSamples).not.toHaveBeenCalled();
    expect(createSampling.mock.calls[0][0].body.strategies[0].strength).toBe(-1);
});

it('discards an in-flight preview after switching goals', async () => {
    const pending = Promise.withResolvers<{ data: string[] }>();
    previewSampling.mockReturnValue(pending.promise);
    render(StudioSamplingWizard, props);
    await fireEvent.click(preview());
    await screen.findByRole('button', { name: 'Previewing…' });
    await choose('Select typical examples');
    expect(previewSampling.mock.calls[0][0].signal.aborted).toBe(true);
    pending.resolve({ data: ['old'] });
    await pending.promise;
    await waitFor(() => expect(preview()).toBeEnabled());
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
    expect(trackEvent).not.toHaveBeenCalled();
});

it('keeps the existing preview when the current goal is chosen again', async () => {
    await previewTwo();
    await choose('Select a diverse subset');
    expect(screen.getByText('Save all 2 previewed images.')).toBeVisible();
    expect(picker()).toHaveFocus();
});

it('reuses the typicality computation when switching to outliers', async () => {
    render(StudioSamplingWizard, props);
    previewSampling.mockResolvedValue({ data: ['a'] });
    await choose('Select typical examples');
    await fireEvent.click(preview());
    await screen.findByText('1 image selected in the grid.');
    await choose('Find outliers');
    await fireEvent.click(preview());
    await waitFor(() => expect(previewSampling).toHaveBeenCalledTimes(2));
    const [typical, outliers] = previewSampling.mock.calls.map(([request]) => request.body);
    expect(outliers.metadata_computations).toEqual(typical.metadata_computations);
    expect(outliers.strategies[0].metadata_key).toBe(typical.strategies[0].metadata_key);
});
