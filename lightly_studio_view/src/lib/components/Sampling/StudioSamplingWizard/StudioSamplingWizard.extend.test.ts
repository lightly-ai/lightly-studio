import { tick } from 'svelte';
import type { PreselectionCounts } from '#lib/api/lightly_studio_local/index.ts';
import { onTestFinished } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import {
    StudioSamplingWizard,
    props,
    preview,
    nameTag,
    saveButton,
    createSampling,
    countSamplingPreselection,
    previewSampling,
    trackEvent,
    setAllSelectedSampleIds,
    selectedSampleIdsByCollection,
    publishCount,
    createTagWithSamples,
    tagListLoading,
    tagListError,
    loadTags
} from './tests/StudioSamplingWizard.testHelpers';

async function extend() {
    const panel = render(StudioSamplingWizard, props);
    await fireEvent.click(screen.getByRole('checkbox', { name: 'Extend an existing selection' }));
    expect(preview()).toBeDisabled();
    await fireEvent.keyDown(screen.getByRole('button', { name: 'Selection to extend' }), {
        key: 'Enter'
    });
    await fireEvent.pointerUp(await screen.findByRole('option', { name: 'Keepers' }));
    return panel;
}

it('previews and saves the kept images together with the requested additional images', async () => {
    publishCount(props.viewParams, 5);
    countSamplingPreselection.mockResolvedValue({
        data: { available: 3, outside_filter: 0, retained: 2 }
    });
    await extend();
    await screen.findByText('2 images kept.');
    const count = screen.getByRole('spinbutton', { name: 'Additional images' });
    expect(count).toHaveValue(3);
    expect(count).toHaveAccessibleDescription('3 available');
    await fireEvent.input(count, { target: { value: '4' } });
    expect(preview()).toBeDisabled();
    expect(count).toHaveAttribute('aria-invalid', 'true');
    expect(count).toHaveAccessibleDescription(/3 available.*Enter 3 or fewer additional images/);
    await fireEvent.input(count, { target: { value: '1' } });
    expect(count).not.toHaveAttribute('aria-invalid', 'true');
    await nameTag('Keepers');
    createSampling.mockRejectedValueOnce(
        new Error('The result tag already exists. Choose a new name.')
    );
    await fireEvent.click(saveButton());
    await screen.findByText(/result tag already exists/);
    await nameTag('Extended');
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 3, n_samples_without_embedding: 0 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 3 images to Extended.');
    const { sampling_result_tag_name, require_new_tag, ...body } =
        createSampling.mock.lastCall![0].body;
    expect(sampling_result_tag_name).toBe('Extended');
    expect(require_new_tag).toBe(true);
    expect(body).toMatchObject({ preselected_tag_id: 'keepers', n_samples_to_select: 1 });
    expect(countSamplingPreselection.mock.lastCall![0].body.filter).toEqual(body.filter);
    previewSampling.mockResolvedValue({ data: ['keep-a', 'keep-b', 'new'] });
    await fireEvent.click(preview());
    await screen.findByText('3 images in total');
    selectedSampleIdsByCollection.set({});
    await screen.findByText('Save will use the original preview (3 images in total).');
    expect(previewSampling.mock.lastCall![0].body).toEqual(body);
    for (const event of ['sampling_submitted', 'sampling_triggered', 'sampling_preview_created']) {
        expect(trackEvent).toHaveBeenCalledWith(
            event,
            expect.objectContaining({ has_preselection: true })
        );
    }
    createTagWithSamples.mockResolvedValue({ data: { tag_id: 'snapshot' } });
    await nameTag('Snapshot');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 3 images to Snapshot.');
    expect(createTagWithSamples.mock.lastCall![0].body.sample_ids).toEqual([
        'keep-a',
        'keep-b',
        'new'
    ]);
});

it('blocks extension while checking the tag, on error, and when a kept image is outside the view', async () => {
    const pending = Promise.withResolvers<{
        data: PreselectionCounts;
    }>();
    countSamplingPreselection.mockReturnValueOnce(pending.promise);
    const defaults = props.client.getDefaultOptions();
    onTestFinished(() => props.client.setDefaultOptions(defaults));
    props.client.setDefaultOptions({ queries: { ...defaults.queries, retry: false } });
    await extend();
    await nameTag('Extended');
    await screen.findByText('Checking selected samples…');
    const count = screen.getByRole('spinbutton', { name: 'Additional images' });
    expect(count).toHaveAccessibleDescription('Loading…');
    expect(preview()).toBeDisabled();
    expect(saveButton()).toBeDisabled();
    pending.reject(new Error('offline'));
    const retry = await screen.findByRole('button', { name: 'Retry' });
    expect(count).not.toHaveAccessibleDescription('Loading…');
    countSamplingPreselection.mockResolvedValue({
        data: { available: 2, outside_filter: 1, retained: 2 }
    });
    await fireEvent.click(retry);
    await screen.findByText(/outside the current filters/);
    expect(saveButton()).toBeDisabled();
    await fireEvent.click(screen.getByRole('checkbox', { name: 'Extend an existing selection' }));
    await waitFor(() => expect(saveButton()).toBeEnabled());
});

it('rechecks the retained tag against a new filter before it allows a request', async () => {
    const originalCount = 18;
    const filteredCount = 4;
    const retained = 2;
    const available = originalCount - retained;
    publishCount(props.viewParams, originalCount);
    countSamplingPreselection.mockResolvedValueOnce({
        data: { available, outside_filter: 0, retained }
    });
    const panel = await extend();
    await screen.findByText('2 images kept.');
    const count = screen.getByRole('spinbutton', { name: 'Additional images' });
    expect(count).toHaveAccessibleDescription(`${available} available`);
    const pending = Promise.withResolvers<{
        data: PreselectionCounts;
    }>();
    countSamplingPreselection.mockReturnValue(pending.promise);
    const viewParams = { ...props.viewParams, filters: { tag_ids: ['filtered'] } };
    publishCount(viewParams, filteredCount);
    await panel.rerender({ ...props, viewParams });
    await screen.findByText('Checking selected samples…');
    expect(count).toHaveAccessibleDescription('Loading…');
    expect(count).toHaveAttribute('max', String(filteredCount));
    expect(preview()).toBeDisabled();
    pending.resolve({ data: { available: filteredCount, outside_filter: retained, retained } });
    await screen.findByText(/outside the current filters/);
    expect(preview()).toBeDisabled();
});

it.each([
    { remaining: 10, previewFirst: true },
    { remaining: 3, previewFirst: true },
    { remaining: 10, previewFirst: false },
    { remaining: 3, previewFirst: false }
])(
    'revalidates a pending extension preview with $remaining additions and previewFirst=$previewFirst',
    async ({ remaining, previewFirst }) => {
        publishCount(props.viewParams, 18);
        countSamplingPreselection.mockResolvedValueOnce({
            data: { available: 16, outside_filter: 0, retained: 2 }
        });
        await extend();
        await screen.findByText('2 images kept.');
        await fireEvent.input(screen.getByRole('spinbutton', { name: 'Additional images' }), {
            target: { value: '4' }
        });
        const selection = Promise.withResolvers<{ data: string[] }>();
        previewSampling.mockReturnValue(selection.promise);
        await fireEvent.click(preview());
        await screen.findByRole('button', { name: 'Previewing…' });
        const { signal } = previewSampling.mock.lastCall![0];
        const check = Promise.withResolvers<{
            data: PreselectionCounts;
        }>();
        countSamplingPreselection.mockReturnValueOnce(check.promise);
        publishCount(props.viewParams, 12);
        await screen.findByText('Checking selected samples…');
        expect(signal.aborted).toBe(false);
        const result = { data: ['a', 'b', 'c', 'd', 'e', 'f'] };
        publishCount({ ...props.viewParams, priority_sample_ids: result.data }, 12);
        if (previewFirst) {
            selection.resolve(result);
            await waitFor(() => expect(props.client.isMutating()).toBe(0));
            await tick();
            expect(screen.queryByText('6 images in total')).toBeNull();
            expect(setAllSelectedSampleIds).not.toHaveBeenCalled();
        }
        check.resolve({ data: { available: remaining, outside_filter: 0, retained: 2 } });
        await screen.findByText(`${remaining} available`);
        expect(signal.aborted).toBe(remaining < 4);
        if (!previewFirst) selection.resolve(result);
        await waitFor(() => expect(props.client.isMutating()).toBe(0));
        await waitFor(() =>
            expect(Boolean(screen.queryByText('6 images in total'))).toBe(remaining >= 4)
        );
        expect(previewSampling).toHaveBeenCalledTimes(1);
    }
);

it('can save a completed preview after a later availability check fails', async () => {
    countSamplingPreselection.mockResolvedValueOnce({
        data: { available: 2, outside_filter: 0, retained: 2 }
    });
    await extend();
    await screen.findByText('2 images kept.');
    const ids = ['kept-a', 'kept-b', 'new-a', 'new-b'];
    previewSampling.mockResolvedValueOnce({ data: ids });
    await fireEvent.click(preview());
    await screen.findByText('4 images in total');
    countSamplingPreselection.mockResolvedValueOnce({
        data: { available: 1, outside_filter: 1, retained: 2 }
    });
    publishCount({ ...props.viewParams, priority_sample_ids: ids }, 2);
    await screen.findByText(/outside the current filters/);
    createTagWithSamples.mockResolvedValue({ data: { tag_id: 'snapshot' } });
    await nameTag('Snapshot');
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 4 images to Snapshot.');
    expect(createTagWithSamples.mock.lastCall![0].body.sample_ids).toEqual(ids);
});

it('shows the retained tag size when the grid still has the previous total', async () => {
    publishCount(props.viewParams, 10);
    countSamplingPreselection.mockResolvedValue({
        data: { available: 6, outside_filter: 0, retained: 3 }
    });
    await extend();
    await screen.findByText('6 available');
    expect(screen.getByText('3 images kept.')).toBeVisible();
});

it.each([
    { cap: '', additions: 4 },
    { cap: '5', additions: 3 },
    { cap: '2', additions: 0 }
])('counts the kept images toward a near-duplicate cap of "$cap"', async ({ cap, additions }) => {
    publishCount(props.viewParams, 8);
    countSamplingPreselection.mockResolvedValue({
        data: { available: 4, outside_filter: 0, retained: 2 }
    });
    await extend();
    await screen.findByText('2 images kept.');
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Remove near-duplicates/ }));
    const maximum = screen.getByRole('spinbutton', { name: 'Maximum images to keep' });
    await nameTag('Distinct');
    for (const invalid of ['1', '7']) {
        await fireEvent.input(maximum, { target: { value: invalid } });
        expect(maximum).toHaveAttribute('aria-invalid', 'true');
        expect(preview()).toBeDisabled();
        expect(saveButton()).toBeDisabled();
    }
    await fireEvent.input(maximum, { target: { value: cap } });
    createSampling.mockResolvedValue({
        data: { n_samples_selected: 2, n_samples_without_embedding: 0 }
    });
    await fireEvent.click(saveButton());
    await screen.findByText('Saved 2 images to Distinct.');
    const { sampling_result_tag_name, require_new_tag, ...body } =
        createSampling.mock.lastCall![0].body;
    expect(sampling_result_tag_name).toBe('Distinct');
    expect(require_new_tag).toBe(true);
    expect(body).toMatchObject({
        preselected_tag_id: 'keepers',
        expected_preselected_count: 2,
        n_samples_to_select: additions
    });
    previewSampling.mockResolvedValue({ data: ['a', 'b'] });
    await fireEvent.click(preview());
    await screen.findByText('2 images in total');
    expect(previewSampling.mock.lastCall![0].body).toEqual(body);
});

it('can retry loading the selection tags', async () => {
    tagListLoading.set(true);
    render(StudioSamplingWizard, props);
    await fireEvent.click(screen.getByRole('checkbox', { name: 'Extend an existing selection' }));
    expect(screen.getByText('Loading selection tags…')).toBeVisible();
    tagListError.set(new Error('offline'));
    tagListLoading.set(false);
    await fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
    expect(loadTags).toHaveBeenCalledTimes(2);
    tagListLoading.set(true);
    await screen.findByText('Loading selection tags…');
    expect(screen.queryByRole('alert')).toBeNull();
    tagListError.set(null);
    tagListLoading.set(false);
    await screen.findByRole('button', { name: 'Selection to extend' });
    expect(preview()).toBeDisabled();
});

it('drops the previous tag minimum while checking a different tag', async () => {
    const viewSize = 8;
    const originalRetained = 5;
    const replacementRetained = 2;
    const requestedMaximum = 3;
    publishCount(props.viewParams, viewSize);
    countSamplingPreselection.mockResolvedValueOnce({
        data: {
            available: viewSize - originalRetained,
            outside_filter: 0,
            retained: originalRetained
        }
    });
    await extend();
    await screen.findByText(`${originalRetained} images kept.`);
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Remove near-duplicates/ }));
    const cap = screen.getByRole('spinbutton', { name: 'Maximum images to keep' });
    await fireEvent.input(cap, { target: { value: String(requestedMaximum) } });
    expect(cap).toHaveAttribute('aria-invalid', 'true');
    const pending = Promise.withResolvers<{ data: PreselectionCounts }>();
    countSamplingPreselection.mockReturnValueOnce(pending.promise);
    await fireEvent.keyDown(screen.getByRole('button', { name: 'Selection to extend' }), {
        key: 'Enter'
    });
    await fireEvent.pointerUp(await screen.findByRole('option', { name: 'Reviewed' }));
    await screen.findByText('Checking selected samples…');
    expect(cap).toHaveAttribute('min', '1');
    expect(cap).not.toHaveAttribute('aria-invalid', 'true');
    expect(preview()).toBeDisabled();
    pending.resolve({
        data: {
            available: viewSize - replacementRetained,
            outside_filter: 0,
            retained: replacementRetained
        }
    });
    await screen.findByText(`${replacementRetained} images kept.`);
    expect(cap).toHaveAttribute('min', String(replacementRetained));
    expect(preview()).toBeEnabled();
});

it.each(['1', '5'])('suspends tag limits while rechecking a maximum of %s', async (value) => {
    const retained = 2;
    const counts = { available: retained, outside_filter: 0, retained };
    countSamplingPreselection.mockResolvedValueOnce({ data: counts });
    await extend();
    await screen.findByText(`${retained} images kept.`);
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Remove near-duplicates/ }));
    const cap = screen.getByRole('spinbutton', { name: 'Maximum images to keep' });
    await fireEvent.input(cap, { target: { value } });
    expect(cap).toHaveAttribute('aria-invalid', 'true');
    const pending = Promise.withResolvers<{ data: PreselectionCounts }>();
    countSamplingPreselection.mockReturnValueOnce(pending.promise);
    await fireEvent.click(screen.getByRole('button', { name: 'Refresh count' }));
    await screen.findByText('Checking selected samples…');
    expect(cap).toHaveAccessibleDescription(/Loading…/);
    expect(cap).not.toHaveAccessibleDescription(/Enter a maximum/);
    expect(cap).not.toHaveAttribute('aria-invalid');
    expect(cap).not.toHaveAttribute('max');
    expect(cap).toHaveAttribute('min', '1');
    pending.resolve({ data: counts });
    await waitFor(() => expect(cap).toHaveAttribute('aria-invalid', 'true'));
    expect(cap).toHaveAccessibleDescription(/Enter a maximum/);
});

it('refreshes a stale retained count and recalculates the additions before retry', async () => {
    countSamplingPreselection.mockResolvedValueOnce({
        data: { available: 2, outside_filter: 0, retained: 2 }
    });
    await extend();
    await screen.findByText('2 images kept.');
    await fireEvent.click(screen.getByRole('button', { name: /Change goal/ }));
    await fireEvent.click(screen.getByRole('button', { name: /^Remove near-duplicates/ }));
    previewSampling.mockRejectedValueOnce(
        new Error('The retained selection changed. Refresh its count and try again.')
    );
    await fireEvent.click(preview());
    await screen.findByText(/retained selection changed/);
    const refresh = Promise.withResolvers<{ data: PreselectionCounts }>();
    countSamplingPreselection.mockReturnValueOnce(refresh.promise);
    const refreshButton = screen.getByRole('button', { name: 'Refresh count' });
    await fireEvent.click(refreshButton);
    await screen.findByText('Checking selected samples…');
    expect(refreshButton).toBeVisible();
    expect(refreshButton).toBeDisabled();
    expect(screen.getByText('2 images kept.')).toBeVisible();
    expect(preview()).toBeDisabled();
    refresh.resolve({ data: { available: 1, outside_filter: 0, retained: 3 } });
    await screen.findByText('3 images kept.');
    previewSampling.mockResolvedValueOnce({ data: ['a', 'b', 'c', 'd'] });
    await fireEvent.click(preview());
    await screen.findByText('4 images in total');
    expect(previewSampling.mock.lastCall![0].body).toMatchObject({
        expected_preselected_count: 3,
        n_samples_to_select: 1
    });
});
