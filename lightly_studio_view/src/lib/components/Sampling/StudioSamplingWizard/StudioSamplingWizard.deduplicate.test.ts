import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    preview,
    nameTag,
    saveButton,
    createSampling,
    createTagWithSamples,
    previewSampling,
    selectedSampleIdsByCollection,
    publishCount,
    trackEvent
} from './tests/StudioSamplingWizard.testHelpers';

const distance = () => screen.getByRole('spinbutton', { name: /Minimum distance/i });
const maximum = () => screen.getByRole('spinbutton', { name: 'Maximum images to keep' });
const edit = (field: HTMLElement, value: string) => fireEvent.input(field, { target: { value } });
async function choose(title: string) {
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: new RegExp('^' + title) }));
}
async function openDeduplication() {
    render(StudioSamplingWizard, props);
    await choose('Remove near-duplicates');
}

it('uses the entire filtered view for a blank maximum and reports the number actually kept', async () => {
    publishCount(props.viewParams, 23);
    await openDeduplication();
    expect(distance()).toHaveValue(0.2);
    expect(maximum()).toHaveValue(null);
    expect(maximum()).toHaveAccessibleDescription(/23 available.*Leave blank/);
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 2, n_samples_without_embedding: 0 }
    });
    await nameTag('Distinct');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 images to Distinct.');
    const { sampling_result_tag_name, ...request } = createSampling.mock.lastCall![0].body;
    expect(sampling_result_tag_name).toBe('Distinct');
    expect(request.n_samples_to_select).toBe(23);
    expect(request.strategies).toEqual([
        {
            strategy_name: 'deduplication',
            strength: 1,
            embedding_model_name: null,
            stopping_condition_minimum_distance: 0.2
        }
    ]);
    previewSampling.mockResolvedValue({ data: ['a', 'b'] });
    await fireEvent.click(preview());
    await screen.findByText('2 images remaining');
    selectedSampleIdsByCollection.set({});
    await screen.findByText('Save will use the original preview (2 images remaining).');
    expect(previewSampling.mock.lastCall![0].body).toEqual(request);
    expect(trackEvent).toHaveBeenCalledWith(
        'sampling_preview_created',
        expect.objectContaining({ goal: 'deduplicate', sample_count: 2 })
    );
    await edit(distance(), '0.0001');
    expect(screen.queryByRole('status')).toBeNull();
    await edit(maximum(), '3');
    await nameTag('Fine distance');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 images to Fine distance.');
    const body = createSampling.mock.lastCall![0].body;
    expect(body.n_samples_to_select).toBe(3);
    expect(body.strategies[0].stopping_condition_minimum_distance).toBe(0.0001);
    expect(createTagWithSamples).not.toHaveBeenCalled();
});

it('validates distance and optional maximum before preview and save', async () => {
    await openDeduplication();
    await nameTag('Distinct');
    for (const value of ['-1', '']) {
        await edit(distance(), value);
        expect(preview()).toBeDisabled();
        expect(saveButton()).toBeDisabled();
    }
    for (const value of ['0', '5']) {
        await edit(distance(), value);
        expect(preview()).toBeEnabled();
    }
    for (const value of ['0', '1.5', '5']) {
        await edit(maximum(), value);
        expect(preview()).toBeDisabled();
        expect(saveButton()).toBeDisabled();
    }
    expect(maximum()).toHaveAccessibleDescription(/Enter a maximum of 4 or less/);
    await edit(maximum(), '');
    expect(saveButton()).toBeEnabled();
    publishCount(props.viewParams, 0);
    await waitFor(() => expect(preview()).toBeDisabled());
    expect(saveButton()).toBeDisabled();
});

it('keeps the normal count independent from the maximum and discards a pending obsolete preview', async () => {
    render(StudioSamplingWizard, props);
    await edit(screen.getByRole('spinbutton', { name: 'Number of images' }), '2');
    await choose('Remove near-duplicates');
    await edit(maximum(), '3');
    const pending = Promise.withResolvers<{ data: string[] }>();
    previewSampling.mockReturnValue(pending.promise);
    await fireEvent.click(preview());
    await screen.findByRole('button', { name: 'Previewing…' });
    await edit(maximum(), '1');
    expect(previewSampling.mock.lastCall![0].signal.aborted).toBe(true);
    pending.resolve({ data: ['obsolete'] });
    await waitFor(() => expect(props.client.isMutating()).toBe(0));
    expect(screen.queryByRole('status')).toBeNull();
    await choose('Select a diverse subset');
    expect(screen.getByRole('spinbutton', { name: 'Number of images' })).toHaveValue(2);
    await choose('Remove near-duplicates');
    expect(maximum()).toHaveValue(1);
});

it('clears an unfinished maximum when its input is left behind on a goal change', async () => {
    await openDeduplication();
    Object.defineProperty(maximum(), 'validity', { configurable: true, value: { badInput: true } });
    await edit(maximum(), '');
    expect(preview()).toBeDisabled();
    await choose('Select a diverse subset');
    await choose('Remove near-duplicates');
    expect(maximum()).toHaveValue(null);
    expect(preview()).toBeEnabled();
});

it('restores the default image count after leaving an unfinished number', async () => {
    render(StudioSamplingWizard, props);
    const count = () => screen.getByRole('spinbutton', { name: 'Number of images' });
    Object.defineProperty(count(), 'validity', { configurable: true, value: { badInput: true } });
    await edit(count(), '');
    expect(preview()).toBeDisabled();
    await choose('Remove near-duplicates');
    await choose('Select a diverse subset');
    expect(count()).toHaveValue(4);
    expect(preview()).toBeEnabled();
});
