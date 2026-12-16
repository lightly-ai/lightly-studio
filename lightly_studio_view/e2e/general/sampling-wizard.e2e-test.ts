import { randomUUID } from 'node:crypto';
import type { Locator, Page, Response } from '@playwright/test';
import type { ImageView, ReadImageSampleIdsRequest, TagView } from '$lib/api/lightly_studio_local';
import type { SamplesPage } from '../pages/samples-page';
import { expect, test as base } from '../utils';
import { cocoDataset } from './fixtures';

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

async function imageIds(
    page: Page,
    collectionUrl: string,
    filters: ReadImageSampleIdsRequest['filters']
): Promise<string[]> {
    const response = await page.request.post(`${collectionUrl}/images/sample_ids`, {
        data: { filters }
    });
    await expect(response).toBeOK();
    return response.json();
}

async function persistedTagIds(page: Page, collectionUrl: string) {
    const ids: string[] = [];
    const limit = 100;
    for (let offset = 0; ; offset += limit) {
        const response = await page.request.get(`${collectionUrl}/tags`, {
            params: { offset, limit }
        });
        await expect(response).toBeOK();
        const tags: TagView[] = await response.json();
        ids.push(...tags.map((tag) => tag.tag_id));
        if (tags.length < limit) return ids.sort();
    }
}

async function openSampling(page: Page, count: number, goal?: string) {
    const samplingRequests: string[] = [];
    page.on('request', (request) => {
        if (request.method() === 'POST' && /\/sampling(?:\/preview)?$/.test(request.url())) {
            samplingRequests.push(request.url());
        }
    });
    await page.getByTestId('side-panel-tabs-sampling').click();
    const panel = page.getByRole('region', { name: 'Sampling wizard' });
    if (goal) {
        await panel.getByRole('button', { name: /Change goal/ }).click();
        await panel.getByRole('button', { name: goal }).click();
    }
    await panel.getByRole('spinbutton', { name: 'Number of images' }).fill(String(count));
    return { panel, samplingRequests };
}

async function preview(page: Page, count: number, goal?: string) {
    const { panel, samplingRequests } = await openSampling(page, count, goal);
    const completed = page.waitForResponse('**/sampling/preview');
    await panel.getByRole('button', { name: 'Preview', exact: true }).click();
    const response = await completed;
    expect(response.ok()).toBe(true);
    const ids: string[] = await response.json();
    expect(ids).toHaveLength(count);
    expect(new Set(ids).size).toBe(count);
    await expect(panel.getByRole('status')).toHaveText(`${count} images selected in the grid.`);
    return { panel, ids, samplingRequests };
}

async function filterByPerson(samplesPage: SamplesPage) {
    const { page } = samplesPage;
    const laterOffsets: number[] = [];
    page.on('request', (request) => {
        if (!request.url().endsWith('/images/list')) return;
        const { filters, pagination } = request.postDataJSON();
        if (
            filters?.sample_filter?.annotations_filter?.annotation_label_ids?.length &&
            pagination.offset > 0
        ) {
            laterOffsets.push(pagination.offset);
        }
    });
    const firstPage = page.waitForResponse(
        (response) =>
            response.url().endsWith('/images/list') &&
            response.request().postDataJSON().filters?.sample_filter?.annotations_filter
                ?.annotation_label_ids?.length > 0
    );
    await samplesPage.clickLabel(cocoDataset.labels.person.name);
    const response = await firstPage;
    const collectionUrl = response.url().replace(/\/images\/list$/, '');
    const { data }: { data: ImageView[] } = await response.json();
    const firstIds = new Set(data.map((image) => image.sample_id));
    expect(firstIds.size).toBe(cocoDataset.defaultPageSize);
    const eligible = await imageIds(page, collectionUrl, response.request().postDataJSON().filters);
    expect(eligible.length).toBeGreaterThan(firstIds.size);
    expect(eligible.length).toBeLessThan(cocoDataset.totalSamples);
    return { collectionUrl, firstIds, eligible, laterOffsets };
}

test('saves filtered images beyond the first grid page without previewing', async ({
    samplesPage,
    page
}) => {
    const { collectionUrl, firstIds, eligible, laterOffsets } = await filterByPerson(samplesPage);
    const count = firstIds.size + 1;
    const { panel, samplingRequests } = await openSampling(page, count);
    await expect(panel.getByText(`${eligible.length} images in the current view.`)).toBeVisible();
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
    await expect(
        panel.getByText(`${cocoDataset.labels.bear.sampleCount} images in the current view.`)
    ).toBeVisible();
    await page.getByRole('button', { name: 'Clear selection', exact: true }).click();
    const name = `snapshot-${randomUUID()}`;
    await panel.getByLabel('Result tag').fill(name);
    await panel.getByRole('button', { name: 'Save tag' }).click();
    await expect(panel.getByText(`Saved ${ids.length} images to ${name}.`)).toBeVisible();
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
    await expect(panel.getByText('Save all 2 previewed images.')).toBeVisible();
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

async function saveDirectly(panel: Locator, collectionUrl: string, count: number) {
    const page = panel.page();
    const name = `direct-${randomUUID()}`;
    await panel.getByLabel('Result tag').fill(name);
    const saved = page.waitForResponse(`${collectionUrl}/sampling`);
    await panel.getByRole('button', { name: 'Save tag' }).click();
    expect((await saved).ok()).toBe(true);
    const response = await page.request.get(collectionUrl.replace('/api/', '/api/v1/') + '/tags', {
        params: { name }
    });
    await expect(response).toBeOK();
    const tag: TagView = await response.json();
    try {
        const unit = count === 1 ? 'image' : 'images';
        await expect(panel.getByText(`Saved ${count} ${unit} to ${name}.`)).toBeVisible();
        return await imageIds(page, collectionUrl, { sample_filter: { tag_ids: [tag.tag_id] } });
    } finally {
        await expect(await page.request.delete(`${collectionUrl}/tags/${tag.tag_id}`)).toBeOK();
    }
}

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
    await panel.getByRole('button', { name: 'Advanced' }).click();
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
    await expect(panel.getByText('Save all 3 previewed images.')).toBeVisible();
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
    await expect(panel.getByText('1 image in the current view.')).toBeVisible();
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
