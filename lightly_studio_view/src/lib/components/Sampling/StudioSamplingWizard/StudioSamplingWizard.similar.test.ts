import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { onTestFinished } from 'vitest';
import type { PreselectionCounts } from '#lib/api/lightly_studio_local/index.ts';
import {
    StudioSamplingWizard,
    props,
    preview,
    nameTag,
    saveButton,
    createSampling,
    countSamplingPreselection,
    hasEmbeddings,
    previewSampling,
    sampleTags,
    tagListLoading,
    tagListError,
    loadTags,
    publishCount,
    trackEvent,
    setAllSelectedSampleIds
} from './tests/StudioSamplingWizard.testHelpers';
import { countSamplingPreselectionOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';

async function chooseSimilar() {
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Find more like my examples/ }));
}

async function chooseTag(label: string, name: string) {
    await fireEvent.keyDown(screen.getByRole('button', { name: label }), { key: 'Enter' });
    await fireEvent.pointerUp(await screen.findByRole('option', { name }));
}

it('previews and saves with the same similarity computation, independently of selection filters', async () => {
    const viewParams = { ...props.viewParams, filters: { tag_ids: ['candidates'] } };
    publishCount(viewParams, 4);
    countSamplingPreselection.mockResolvedValue({
        data: { retained: 2, outside_filter: 0, available: 2 }
    });
    render(StudioSamplingWizard, { ...props, viewParams });
    await chooseSimilar();
    await nameTag('Similar images');
    expect(preview()).toBeDisabled();
    expect(saveButton()).toBeDisabled();
    await chooseTag('Example tag', 'Keepers');
    await waitFor(() => expect(preview()).toBeEnabled());
    expect(countSamplingPreselection.mock.lastCall![0]).toMatchObject({
        path: { collection_id: props.collectionId, tag_id: 'keepers' }
    });
    expect(countSamplingPreselection.mock.lastCall![0].body).toEqual({ similarity_search: true });
    await fireEvent.click(screen.getByRole('checkbox', { name: 'Extend an existing selection' }));
    await chooseTag('Selection to extend', 'Keepers');
    await screen.findByText('2 images kept.');
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 4, n_samples_without_embedding: 0 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 4 images to Similar images.');
    const { sampling_result_tag_name, require_new_tag, ...direct } =
        createSampling.mock.lastCall![0].body;
    expect(sampling_result_tag_name).toBe('Similar images');
    expect(require_new_tag).toBe(true);
    const key = direct.strategies[0].metadata_key;
    expect(direct).toMatchObject({
        strategies: [{ strategy_name: 'weights', strength: 1, metadata_key: key }],
        metadata_computations: [
            { kind: 'similarity', metadata_name: key, query_tag_id: 'keepers' }
        ],
        preselected_tag_id: 'keepers',
        filter: { sample_filter: { tag_ids: ['candidates'] } }
    });
    previewSampling.mockResolvedValue({ data: ['a', 'b', 'c', 'd'] });
    await waitFor(() => expect(preview()).toBeEnabled());
    await fireEvent.click(preview());
    await screen.findByText('4 images in total');
    expect(previewSampling.mock.lastCall![0].body).toEqual(direct);
    expect(trackEvent).toHaveBeenCalledWith(
        'sampling_preview_created',
        expect.objectContaining({ goal: 'similar' })
    );
    sampleTags.set([
        { tag_id: 'keepers', name: 'Keepers' },
        { tag_id: 'other', name: 'Other' }
    ]);
    const otherMembers = Promise.withResolvers<{ data: PreselectionCounts }>();
    countSamplingPreselection.mockReturnValueOnce(otherMembers.promise);
    await chooseTag('Example tag', 'Other');
    await screen.findByText('Loading example images…');
    expect(screen.queryByText('4 images in total')).toBeNull();
    expect(preview()).toBeDisabled();
    otherMembers.resolve({ data: { retained: 0, outside_filter: 0, available: 4 } });
    await screen.findByText('Choose an example tag that contains images.');
    expect(preview()).toBeDisabled();
});

it('shows tag list loading, retry, and an empty collection separately', async () => {
    sampleTags.set([]);
    tagListLoading.set(true);
    render(StudioSamplingWizard, props);
    await chooseSimilar();
    await screen.findByText('Loading example tags…');
    expect(loadTags).toHaveBeenCalledTimes(1);
    tagListLoading.set(false);
    tagListError.set(new Error('Offline'));
    await screen.findByText('Could not load the example tags.');
    await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(loadTags).toHaveBeenCalledTimes(2);
    tagListError.set(null);
    await screen.findByText('Create a sample tag containing example images.');
    expect(preview()).toBeDisabled();
});

it('blocks submission while looking up example images and retries a failed lookup', async () => {
    const defaults = props.client.getDefaultOptions();
    onTestFinished(() => props.client.setDefaultOptions(defaults));
    props.client.setDefaultOptions({ queries: { retry: false } });
    const pending = Promise.withResolvers<{ data: PreselectionCounts }>();
    countSamplingPreselection.mockReturnValueOnce(pending.promise);
    render(StudioSamplingWizard, props);
    await chooseSimilar();
    await chooseTag('Example tag', 'Keepers');
    await screen.findByText('Loading example images…');
    await nameTag('Result');
    expect(preview()).toBeDisabled();
    expect(saveButton()).toBeDisabled();
    pending.reject(new Error('Offline'));
    await screen.findByText('Could not load the example images.');
    countSamplingPreselection.mockResolvedValue({
        data: { retained: 0, outside_filter: 0, available: 4 }
    });
    await fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    await screen.findByText('Choose an example tag that contains images.');
    expect(preview()).toBeDisabled();
    expect(saveButton()).toBeDisabled();
});

it('discards an in-flight preview when the selected example tag disappears', async () => {
    countSamplingPreselection.mockResolvedValue({
        data: { retained: 1, outside_filter: 0, available: 3 }
    });
    const pending = Promise.withResolvers<{ data: string[] }>();
    previewSampling.mockReturnValue(pending.promise);
    render(StudioSamplingWizard, props);
    await chooseSimilar();
    await chooseTag('Example tag', 'Keepers');
    await waitFor(() => expect(preview()).toBeEnabled());
    await fireEvent.click(preview());
    await screen.findByRole('button', { name: 'Previewing…' });
    sampleTags.set([{ tag_id: 'another', name: 'Another tag' }]);
    await screen.findByText('This example tag is unavailable. Choose another tag.');
    await waitFor(() => expect(previewSampling.mock.lastCall![0].signal.aborted).toBe(true));
    pending.resolve({ data: ['stale'] });
    await waitFor(() => expect(props.client.isMutating()).toBe(0));
    expect(preview()).toBeDisabled();
    expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
});

it.each([
    { hasModel: false, outside: 0 },
    { hasModel: true, outside: 1 }
])(
    'blocks a tag without usable embeddings (default model $hasModel, outside $outside)',
    async ({ hasModel, outside }) => {
        hasEmbeddings.mockResolvedValue({ data: hasModel });
        countSamplingPreselection.mockResolvedValue({
            data: { retained: 1, outside_filter: outside, available: 0 }
        });
        render(StudioSamplingWizard, props);
        await chooseSimilar();
        await chooseTag('Example tag', 'Keepers');
        await nameTag('Similar images');
        await screen.findByText('Choose an example tag with embeddings for at least one image.');
        expect(preview()).toBeDisabled();
        expect(saveButton()).toBeDisabled();
    }
);

it('keeps a partly embedded tag usable during refresh and blocks it when its last embedding is gone', async () => {
    const retained = 2;
    countSamplingPreselection.mockResolvedValue({
        data: { retained, outside_filter: 1, available: 0 }
    });
    render(StudioSamplingWizard, props);
    await chooseSimilar();
    await chooseTag('Example tag', 'Keepers');
    await waitFor(() => expect(preview()).toBeEnabled());

    const refresh = Promise.withResolvers<{ data: PreselectionCounts }>();
    countSamplingPreselection.mockReturnValueOnce(refresh.promise);
    const reloaded = props.client.refetchQueries(
        countSamplingPreselectionOptions({
            path: { collection_id: props.collectionId, tag_id: 'keepers' },
            body: { similarity_search: true }
        })
    );
    await waitFor(() => expect(countSamplingPreselection).toHaveBeenCalledTimes(2));
    expect(preview()).toBeEnabled();

    refresh.resolve({ data: { retained, outside_filter: retained, available: 0 } });
    await reloaded;
    await screen.findByText('Choose an example tag with embeddings for at least one image.');
    expect(preview()).toBeDisabled();
});
