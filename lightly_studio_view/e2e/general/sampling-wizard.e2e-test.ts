import { randomUUID } from 'node:crypto';
import type { Response } from '@playwright/test';
import type { ImageView, TagView } from '#lib/api/lightly_studio_local/index.ts';
import { expect, test as base } from '../utils';
import { cocoDataset } from './fixtures';
import {
    filterByPerson,
    imageIds,
    openSampling,
    persistedTagIds,
    preview,
    saveDirectly
} from './sampling-wizard.helpers';

const test = base.extend<{ createdTags: Response[] }>({
    createdTags: async ({ page }, use) => {
        const created: Response[] = [];
        page.on('response', (response) => {
            if (/\/tags(?:\/with_samples)?$/.test(response.url()) && response.status() === 201)
                created.push(response);
        });
        await use(created);
        for (const response of created) {
            const tag: TagView = await response.json();
            const tagsUrl = response.url().replace(/\/with_samples$/, '');
            await expect(await page.request.delete(`${tagsUrl}/${tag.tag_id}`)).toBeOK();
        }
    }
});

// Keep the first filtered page taller than the viewport so the grid need not prefetch.
test.use({ viewport: { width: 1280, height: 720 } });

test('saves filtered images beyond the first grid page without previewing', async ({
    samplesPage,
    page
}) => {
    const { collectionUrl, firstIds, eligible, laterOffsets } = await filterByPerson(samplesPage);
    const count = firstIds.size + 1;
    const { panel, samplingRequests } = await openSampling(page, count);
    await expect(panel.getByText(`${eligible.length} available`)).toBeVisible();
    const ids = await saveDirectly(panel, collectionUrl, count);

    expect(samplingRequests).toEqual([`${collectionUrl}/sampling`]);
    expect(laterOffsets).toEqual([]);
    expect(ids).toHaveLength(count);
    expect(new Set(ids).size).toBe(count);
    expect(ids.every((id) => eligible.includes(id))).toBe(true);
    expect(ids.some((id) => !firstIds.has(id))).toBe(true);
});

test('saves the filtered preview across grid pages after changing the filter', async ({
    samplesPage,
    page,
    createdTags
}) => {
    const { collectionUrl, firstIds, eligible, laterOffsets } = await filterByPerson(samplesPage);
    const originalTags = await persistedTagIds(page, collectionUrl);

    const previewPage = page.waitForResponse(
        (response) =>
            response.url().endsWith('/images/list') &&
            response.request().postDataJSON().priority_sample_ids?.length > 0
    );
    const { panel, ids, samplingRequests } = await preview(page, firstIds.size + 1);
    const reordered: { data: ImageView[]; total_count: number } = await (await previewPage).json();
    expect(reordered.total_count).toBe(eligible.length);
    expect(reordered.data).toHaveLength(firstIds.size);
    expect(reordered.data.every((image) => ids.includes(image.sample_id))).toBe(true);
    await expect(samplesPage.getSamples().first()).toHaveAttribute(
        'data-sample-name',
        reordered.data[0].file_name
    );
    expect(laterOffsets).toEqual([]);
    expect(ids.every((id) => eligible.includes(id))).toBe(true);
    expect(ids.some((id) => !firstIds.has(id))).toBe(true);
    expect(await persistedTagIds(page, collectionUrl)).toEqual(originalTags);

    await samplesPage.clickLabel(cocoDataset.labels.person.name);
    await samplesPage.clickLabel(cocoDataset.labels.bear.name);
    await expect(panel.getByText(`${cocoDataset.labels.bear.sampleCount} available`)).toBeVisible();
    await page.getByRole('button', { name: 'Clear selection', exact: true }).click();
    await expect(panel.getByRole('status')).toContainText('All will be saved.');
    const name = `snapshot-${randomUUID()}`;
    await panel.getByLabel('Result tag').fill(name);
    await panel.getByRole('button', { name: 'Save tag' }).click();
    await expect(panel.getByText(`Saved ${ids.length} images to ${name}.`)).toBeVisible();
    await expect(panel.getByRole('status')).toHaveCount(1);
    expect(createdTags).toHaveLength(1);
    const tag: TagView = await createdTags[0].json();
    expect(
        (await imageIds(page, collectionUrl, { sample_filter: { tag_ids: [tag.tag_id] } })).sort()
    ).toEqual([...ids].sort());
    expect(samplingRequests).toHaveLength(1);
});

test('keeps the preview when the server does not support saving it', async ({
    samplesPage,
    page,
    createdTags
}) => {
    await expect(samplesPage.getSamples().first()).toBeVisible();
    const { panel } = await preview(page, 2);
    await page.route('**/tags/with_samples', (route) => route.fulfill({ status: 404 }));
    const name = `unsupported-${randomUUID()}`;
    await panel.getByLabel('Result tag').fill(name);
    await panel.getByRole('button', { name: 'Save tag' }).click();
    await expect(panel.getByRole('alert')).toContainText('Could not create the tag');
    await expect(panel.getByLabel('Result tag')).toHaveValue(name);
    await expect(panel.getByRole('status')).toHaveCount(0);
    await panel.getByLabel('Result tag').fill(name + '-retry');
    await expect(panel.getByRole('status')).toHaveText('Preview ready');
    expect(createdTags).toHaveLength(0);
});

test('preserves a conflicting tag and retries saving the preview atomically', async ({
    samplesPage,
    page,
    createdTags
}) => {
    const existing = `existing-${randomUUID()}`;
    await samplesPage.getSamples().first().click();
    await samplesPage.createTag(existing);
    const original: TagView = await createdTags[0].json();
    const collectionUrl = createdTags[0].url().replace(/\/tags$/, '');
    const originalFilter = { sample_filter: { tag_ids: [original.tag_id] } };
    const originalIds = await imageIds(page, collectionUrl, originalFilter);
    expect(originalIds).toHaveLength(1);
    const previewSize = 2;
    const { panel, ids, samplingRequests } = await preview(page, previewSize);
    const name = panel.getByLabel('Result tag');
    const save = panel.getByRole('button', { name: 'Save tag' });
    await name.fill(existing);
    await save.click();
    await expect(panel.getByRole('alert')).toContainText('already exists');

    const result = `retry-${randomUUID()}`;
    await name.fill(result);
    const saveUrl = collectionUrl + '/tags/with_samples';
    await page.route(
        saveUrl,
        (route) =>
            route.continue({
                postData: { name: result, sample_ids: [...ids, randomUUID()] }
            }),
        { times: 1 }
    );
    const failedSave = page.waitForResponse(saveUrl);
    await save.click();
    expect((await failedSave).status()).toBe(400);
    await expect(panel.getByRole('alert')).toContainText('Could not create the tag');
    await expect(panel.getByText(/^Saved /)).toHaveCount(0);
    expect(createdTags).toHaveLength(1);
    await save.click();
    await expect(panel.getByText(`Saved ${previewSize} images to ${result}.`)).toBeVisible();
    expect(createdTags).toHaveLength(2);
    const tag: TagView = await createdTags[1].json();
    const resultFilter = { sample_filter: { tag_ids: [tag.tag_id] } };
    expect((await imageIds(page, collectionUrl, resultFilter)).sort()).toEqual([...ids].sort());
    expect(await imageIds(page, collectionUrl, originalFilter)).toEqual(originalIds);
    expect(samplingRequests).toHaveLength(1);
});

test('accepts a minimum distance typed in scientific notation', async ({ samplesPage, page }) => {
    await expect(samplesPage.getSamples().first()).toBeVisible();
    await page.getByTestId('side-panel-tabs-sampling').click();
    const panel = page.getByRole('region', { name: 'Sampling wizard' });
    await panel.getByRole('button', { name: /Change goal/ }).click();
    await panel.getByRole('button', { name: /^Remove near-duplicates/ }).click();
    const distance = panel.getByRole('spinbutton', { name: /minimum distance/i });
    const previewButton = panel.getByRole('button', { name: 'Preview', exact: true });
    await distance.fill('');
    await distance.pressSequentially('1e');
    await expect(previewButton).toBeDisabled();
    await distance.pressSequentially('-3');
    await expect(distance).toHaveValue('1e-3');
    await expect(previewButton).toBeEnabled();
    const completed = page.waitForResponse('**/sampling/preview');
    await previewButton.click();
    const response = await completed;
    expect(response.ok()).toBe(true);
    expect(response.request().postDataJSON().strategies).toEqual([
        expect.objectContaining({
            strategy_name: 'deduplication',
            stopping_condition_minimum_distance: 0.001
        })
    ]);
});

for (const goal of ['diverse', 'deduplicate', 'similarity']) {
    test(`extends a tag and saves the exact ${goal} preview`, async ({
        samplesPage,
        page,
        createdTags
    }) => {
        const source = `kept-${randomUUID()}`;
        await samplesPage.getSamples().first().click();
        await samplesPage.createTag(source);
        const original: TagView = await createdTags[0].json();
        const collectionUrl = createdTags[0].url().replace(/\/tags$/, '');
        const members = (tagId: string) =>
            imageIds(page, collectionUrl, { sample_filter: { tag_ids: [tagId] } });
        const [kept] = await members(original.tag_id);
        await page.getByTestId('side-panel-tabs-sampling').click();
        const panel = page.getByRole('region', { name: 'Sampling wizard' });
        await panel.getByRole('checkbox', { name: 'Extend an existing selection' }).check();
        await panel.getByRole('button', { name: 'Selection to extend' }).click();
        await page.getByRole('option', { name: source }).click();
        await expect(panel.getByText('1 image kept.')).toBeVisible();
        if (goal === 'deduplicate') {
            await panel.getByRole('button', { name: /Change goal/ }).click();
            await panel.getByRole('button', { name: /^Remove near-duplicates/ }).click();
            await panel.getByRole('spinbutton', { name: 'Maximum images to keep' }).fill('1');
            expect(await saveDirectly(panel, collectionUrl, 1)).toEqual([kept]);
            await panel.getByRole('spinbutton', { name: 'Maximum images to keep' }).fill('2');
            await panel.getByRole('spinbutton', { name: /minimum distance/i }).fill('0');
        } else {
            if (goal === 'similarity') {
                await panel.getByRole('button', { name: /Change goal/ }).click();
                await panel.getByRole('button', { name: /^Find more like my examples/ }).click();
                await panel.getByRole('button', { name: 'Example tag' }).click();
                await page.getByRole('option', { name: source }).click();
            }
            await panel.getByRole('spinbutton', { name: 'Additional images' }).fill('1');
        }
        const completed = page.waitForResponse('**/sampling/preview');
        await panel.getByRole('button', { name: 'Preview', exact: true }).click();
        const response = await completed;
        expect(response.ok()).toBe(true);
        const ids: string[] = await response.json();
        expect(ids).toHaveLength(2);
        expect(new Set(ids).size).toBe(2);
        expect(ids).toContain(kept);
        const result = `extended-${randomUUID()}`;
        await panel.getByLabel('Result tag').fill(result);
        await panel.getByRole('button', { name: 'Save tag' }).click();
        await expect(panel.getByText(`Saved 2 images to ${result}.`)).toBeVisible();
        const saved: TagView = await createdTags[1].json();
        expect((await members(saved.tag_id)).sort()).toEqual([...ids].sort());
        expect(await members(original.tag_id)).toEqual([kept]);
    });
}

test('balances images across all annotation sources', async ({ samplesPage, page }) => {
    await expect(samplesPage.getSamples().first()).toBeVisible();
    const response = page.waitForResponse('**/sampling/preview');
    const previewSize = 4;
    await preview(page, previewSize, 'Balance my subset');
    expect((await response).request().postDataJSON().strategies).toEqual([
        expect.objectContaining({
            strategy_name: 'balance',
            annotation_source_id: null,
            target_distribution: 'uniform'
        })
    ]);
});

test('applies an advanced combination to a preview and saves its exact images', async ({
    page,
    samplesPage,
    createdTags
}) => {
    await samplesPage.clickLabel(cocoDataset.labels.person.name);
    await page.getByTestId('side-panel-tabs-sampling').click();
    const panel = page.getByRole('region', { name: 'Sampling wizard' });
    await panel.getByRole('spinbutton', { name: 'Number of images' }).fill('3');
    const header = panel.locator('header');
    const advanced = header.getByRole('button', { name: 'Advanced' });
    await panel.getByRole('button', { name: /Change goal/ }).click();
    await panel.getByRole('button', { name: 'Save tag' }).scrollIntoViewIfNeeded();
    await expect(advanced).toBeInViewport({ ratio: 1 });
    await expect(header.getByRole('button', { name: 'Close sampling wizard' })).toBeInViewport();
    await advanced.click();
    const dialog = page.getByRole('dialog', { name: 'Advanced sampling' });
    await dialog.getByTestId('add-strategy-button').click();
    await page.getByTestId('add-strategy-typicality').click();
    await dialog.getByRole('spinbutton', { name: 'Strength' }).last().fill('0.5');
    await dialog.getByRole('button', { name: 'Apply' }).click();
    const completed = page.waitForResponse('**/sampling/preview');
    await panel.getByRole('button', { name: 'Preview', exact: true }).click();
    const response = await completed;
    expect(response.ok()).toBe(true);
    const ids: string[] = await response.json();
    expect(ids).toHaveLength(3);
    const body = response.request().postDataJSON();
    expect(body.strategies).toMatchObject([
        { strategy_name: 'diversity', strength: 1 },
        { strategy_name: 'weights', strength: 0.5 }
    ]);
    expect(body.metadata_computations).toEqual([
        { kind: 'typicality', metadata_name: body.strategies[1].metadata_key }
    ]);
    await expect(panel.getByText('Preview ready')).toBeVisible();
    const name = 'combined-' + randomUUID();
    await panel.getByLabel('Result tag').fill(name);
    await panel.getByRole('button', { name: 'Save tag' }).click();
    await expect(panel.getByText(`Saved 3 images to ${name}.`)).toBeVisible();
    const tag: TagView = await createdTags[0].json();
    const url = createdTags[0].url().replace(/\/tags\/with_samples$/, '');
    expect(
        (await imageIds(page, url, { sample_filter: { tag_ids: [tag.tag_id] } })).sort()
    ).toEqual(ids.sort());
});

test('samples a tag within the current annotation filter using the keyboard', async ({
    samplesPage,
    page,
    createdTags
}) => {
    await samplesPage.clickLabel(cocoDataset.labels.person.name);
    await samplesPage.getSamples().first().click();
    await samplesPage.createTag('source-' + randomUUID());
    const tag: TagView = await createdTags[0].json();
    await page.getByTestId('tag-actions-trigger-' + tag.tag_id).press('Enter');
    await page.getByRole('button', { name: 'Filter to this tag and sample' }).press('Enter');

    const panel = page.getByRole('region', { name: 'Sampling wizard' });
    await expect(panel.getByText('1 available')).toBeVisible();
    await expect(
        panel.getByRole('checkbox', { name: 'Extend an existing selection' })
    ).not.toBeChecked();
    const completed = page.waitForResponse('**/sampling/preview');
    await panel.getByRole('button', { name: 'Preview', exact: true }).click();
    const response = await completed;
    expect(response.ok()).toBe(true);
    const body = response.request().postDataJSON();
    expect(body.filter.sample_filter.tag_ids).toEqual([tag.tag_id]);
    expect(body.filter.sample_filter.annotations_filter.annotation_label_ids).toHaveLength(1);
    expect(body.preselected_tag_id).toBeUndefined();
});
