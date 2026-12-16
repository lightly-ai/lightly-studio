import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    collectionId,
    preview,
    nameTag,
    saveButton,
    createSampling,
    createTagWithSamples,
    previewSampling,
    getMetadataInfo,
    readAnnotationLabels,
    readImages,
    publishCount
} from './tests/setupTests';
import {
    getMetadataInfoOptions,
    readAnnotationLabelsOptions
} from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';

import { getSamplingViewCountKey } from '$lib/hooks/useInvalidateAnnotationGridQueries';

const balance = () => screen.getByRole('button', { name: /^Balance my subset/ });
const numeric = () => screen.getByRole('button', { name: /^Select by a numeric value/ });
const openGoals = () => fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
const fields = [
    { name: 'weather', type: 'string' },
    { name: 'indoors', type: 'boolean' },
    { name: 'confidence', type: 'float' },
    { name: 'count', type: 'integer' }
];
function offerFields() {
    readImages.mockResolvedValue({ data: { total_count: 0 } });
    getMetadataInfo.mockResolvedValue({ data: fields });
    readAnnotationLabels.mockResolvedValue({ data: [{ annotation_label_name: 'cat' }] });
}
async function select(label: string, value: string) {
    await fireEvent.keyDown(screen.getByRole('button', { name: label }), { key: 'Enter' });
    await fireEvent.pointerUp(await screen.findByRole('option', { name: value }));
}
async function runPreview() {
    previewSampling.mockResolvedValue({ data: ['a'] });
    await waitFor(() => expect(preview()).toBeEnabled());
    await fireEvent.click(preview());
    await screen.findByText('Save all 1 previewed image.');
    return previewSampling.mock.lastCall![0].body;
}
async function save() {
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 1, n_samples_without_embedding: 0 }
    });
    await nameTag('Subset');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 1 image to Subset.');
    const { sampling_result_tag_name, ...body } = createSampling.mock.lastCall![0].body;
    expect(sampling_result_tag_name).toBe('Subset');
    return body;
}

it('explains unavailable goals while options load, fail, or have no eligible fields', async () => {
    const pending = Promise.withResolvers<{ data: typeof fields }>();
    getMetadataInfo.mockReturnValue(pending.promise);
    render(StudioSamplingWizard, props);
    await openGoals();
    expect(numeric()).toBeDisabled();
    expect(balance()).toHaveTextContent('Loading');
    pending.reject(new Error('offline'));
    await waitFor(() => expect(numeric()).toHaveTextContent('Could not load'));
    expect(balance()).toBeDisabled();
    getMetadataInfo.mockResolvedValue({ data: [] });
    await props.client.refetchQueries(
        getMetadataInfoOptions({ path: { collection_id: collectionId } })
    );
    await waitFor(() => expect(numeric()).toHaveTextContent('Index a numeric metadata field'));
    expect(balance()).toHaveTextContent('Add annotations or categorical metadata');
});

it('balances all annotation sources or the selected categorical field', async () => {
    offerFields();
    getMetadataInfo.mockResolvedValue({
        data: [...fields, { name: 'Annotation classes', type: 'string' }]
    });
    render(StudioSamplingWizard, props);
    await openGoals();
    await waitFor(() => expect(balance()).toBeEnabled());
    await fireEvent.click(balance());
    expect(screen.getByRole('button', { name: 'Balance by' })).toHaveTextContent(
        'Annotation classes'
    );
    expect((await runPreview()).strategies).toEqual([
        {
            strategy_name: 'balance',
            target_distribution: 'uniform',
            strength: 1,
            annotation_source_id: null
        }
    ]);
    await select('Balance by', 'Annotation classes (metadata)');
    const direct = await save();
    expect(direct.strategies).toEqual([
        {
            strategy_name: 'metadata_balance',
            metadata_key: 'Annotation classes',
            target_distribution: 'uniform',
            strength: 1
        }
    ]);
    expect(await runPreview()).toEqual(direct);
});

it('uses the selected numeric field and direction and cancels previews for removed fields', async () => {
    offerFields();
    render(StudioSamplingWizard, props);
    await openGoals();
    await waitFor(() => expect(numeric()).toBeEnabled());
    await fireEvent.click(numeric());
    expect((await runPreview()).strategies).toEqual([
        { strategy_name: 'weights', metadata_key: 'confidence', strength: 1 }
    ]);
    await select('Numeric field', 'count');
    await select('Prefer', 'Lower values');
    const direct = await save();
    expect(direct.strategies).toEqual([
        { strategy_name: 'weights', metadata_key: 'count', strength: -1 }
    ]);
    previewSampling.mockReturnValue(new Promise(() => {}));
    await fireEvent.click(preview());
    await screen.findByRole('button', { name: 'Previewing…' });
    expect(previewSampling.mock.lastCall![0].body).toEqual(direct);
    props.client.setQueryData(
        getMetadataInfoOptions({ path: { collection_id: collectionId } }).queryKey,
        fields.slice(0, -1)
    );
    await waitFor(() => expect(preview()).toBeDisabled());
    expect(previewSampling.mock.lastCall![0].signal.aborted).toBe(true);
    expect(screen.getByRole('button', { name: 'Numeric field' })).toHaveTextContent('unavailable');
    await select('Numeric field', 'confidence');
    expect(preview()).toBeEnabled();
});

it('offers only typed fields and can balance categorical fields without annotation classes', async () => {
    getMetadataInfo.mockResolvedValue({ data: fields });
    render(StudioSamplingWizard, props);
    await openGoals();
    await waitFor(() => expect(balance()).toBeEnabled());
    await fireEvent.click(balance());
    const trigger = screen.getByRole('button', { name: 'Balance by' });
    expect(trigger).toHaveTextContent('weather');
    await fireEvent.keyDown(trigger, { key: 'Enter' });
    expect(screen.getAllByRole('option').map((option) => option.textContent?.trim())).toEqual([
        'weather',
        'indoors'
    ]);
});

it('disables class balancing when its last class disappears and preserves the categorical alternative', async () => {
    offerFields();
    render(StudioSamplingWizard, props);
    await openGoals();
    await waitFor(() => expect(balance()).toBeEnabled());
    await fireEvent.click(balance());
    await nameTag('Subset');
    const pending = Promise.withResolvers<{ data: string[] }>();
    previewSampling.mockReturnValue(pending.promise);
    await fireEvent.click(preview());
    await screen.findByRole('button', { name: 'Previewing…' });
    props.client.setQueryData(
        readAnnotationLabelsOptions({ path: { collection_id: collectionId } }).queryKey,
        []
    );
    await waitFor(() => expect(preview()).toBeDisabled());
    expect(saveButton()).toBeDisabled();
    expect(previewSampling.mock.lastCall![0].signal.aborted).toBe(true);
    pending.resolve({ data: ['stale'] });
    await select('Balance by', 'weather');
    expect(preview()).toBeEnabled();
    expect(saveButton()).toBeEnabled();
});

it('requires a value on every candidate in either numeric direction and rechecks the filtered view', async () => {
    offerFields();
    const pending = Promise.withResolvers<{ data: { total_count: number } }>();
    readImages.mockReturnValueOnce(pending.promise);
    const panel = render(StudioSamplingWizard, props);
    await openGoals();
    await waitFor(() => expect(numeric()).toBeEnabled());
    await fireEvent.click(numeric());
    await nameTag('Subset');
    await fireEvent.input(screen.getByRole('spinbutton'), { target: { value: '1' } });
    expect(screen.getByText('Checking numeric field coverage…')).toBeVisible();
    expect(preview()).toBeDisabled();
    expect(saveButton()).toBeDisabled();
    pending.resolve({ data: { total_count: 1 } });
    await screen.findByText(/Some images in this view have no value for confidence/);
    expect(preview()).toBeDisabled();
    await select('Prefer', 'Lower values');
    expect(preview()).toBeDisabled();
    expect(saveButton()).toBeDisabled();
    expect(readImages).toHaveBeenCalledTimes(1);
    const view = {
        ...props.viewParams,
        filters: { tag_ids: ['scored'] },
        categorical_metadata_values: { weather: ['sunny'] }
    };
    publishCount(view, 2);
    await panel.rerender({ ...props, viewParams: view });
    await waitFor(() => expect(saveButton()).toBeEnabled());
    expect(readImages.mock.lastCall![0].body.filters.sample_filter).toMatchObject({
        tag_ids: ['scored'],
        metadata_filters: [
            { key: 'weather', op: 'in', value: ['sunny'] },
            { key: 'confidence', op: 'in', value: [null] }
        ]
    });
    expect((await runPreview()).strategies[0].strength).toBe(-1);
});

it('allows a failed numeric coverage check to be retried', async () => {
    offerFields();
    readImages.mockRejectedValueOnce(new Error('offline'));
    render(StudioSamplingWizard, props);
    await openGoals();
    await waitFor(() => expect(numeric()).toBeEnabled());
    await fireEvent.click(numeric());
    await screen.findByText('Could not check numeric field coverage.');
    expect(preview()).toBeDisabled();
    await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await waitFor(() => expect(preview()).toBeEnabled());
});

it('saves the exact numeric preview when the new view has missing values', async () => {
    offerFields();
    const panel = render(StudioSamplingWizard, props);
    await openGoals();
    await waitFor(() => expect(numeric()).toBeEnabled());
    await fireEvent.click(numeric());
    await runPreview();
    readImages.mockResolvedValue({ data: { total_count: 1 } });
    const view = { ...props.viewParams, filters: { tag_ids: ['other'] } };
    publishCount(view, 2);
    await panel.rerender({ ...props, viewParams: view });
    await screen.findByText(/Some images in this view have no value for confidence/);
    expect(preview()).toBeDisabled();
    createTagWithSamples.mockResolvedValue({ data: { tag_id: 'saved' } });
    await nameTag('Previewed');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 1 image to Previewed.');
    expect(createTagWithSamples).toHaveBeenCalledWith(
        expect.objectContaining({ body: { name: 'Previewed', sample_ids: ['a'] } })
    );
    expect(createSampling).not.toHaveBeenCalled();
});

it.each([0, 1])(
    'holds a numeric preview until coverage refresh returns %i missing images',
    async (missing) => {
        offerFields();
        render(StudioSamplingWizard, props);
        await openGoals();
        await waitFor(() => expect(numeric()).toBeEnabled());
        await fireEvent.click(numeric());
        await nameTag('Subset');
        await waitFor(() => expect(saveButton()).toBeEnabled());
        const sampling = Promise.withResolvers<{ data: string[] }>();
        previewSampling.mockReturnValue(sampling.promise);
        await fireEvent.click(preview());
        const signal = previewSampling.mock.lastCall![0].signal;
        const pending = Promise.withResolvers<{ data: { total_count: number } }>();
        readImages.mockReturnValueOnce(pending.promise);
        void props.client.invalidateQueries({ queryKey: getSamplingViewCountKey(collectionId) });
        await screen.findByText('Checking numeric field coverage…');
        sampling.resolve({ data: ['a'] });
        await waitFor(() => expect(preview()).toBeDisabled());
        expect(saveButton()).toBeDisabled();
        expect(signal.aborted).toBe(false);
        expect(screen.queryByText('Save all 1 previewed image.')).toBeNull();
        pending.resolve({ data: { total_count: missing } });
        if (missing) {
            await screen.findByText(/Some images in this view have no value for confidence/);
            expect(saveButton()).toBeDisabled();
            expect(signal.aborted).toBe(true);
        } else {
            await screen.findByText('Save all 1 previewed image.');
            expect(saveButton()).toBeEnabled();
        }
    }
);
