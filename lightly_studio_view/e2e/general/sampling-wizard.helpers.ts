import { randomUUID } from 'node:crypto';
import type { Locator, Page } from '@playwright/test';
import type { ImageView, ReadImageSampleIdsRequest, TagView } from '$lib/api/lightly_studio_local';
import type { SamplesPage } from '../pages';
import { expect } from '../utils';
import { cocoDataset } from './fixtures';

export async function imageIds(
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

export async function persistedTagIds(page: Page, collectionUrl: string) {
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

export async function openSampling(page: Page, count: number, goal?: string) {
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

export async function preview(page: Page, count: number, goal?: string) {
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

export async function filterByPerson(samplesPage: SamplesPage) {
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

export async function saveDirectly(panel: Locator, collectionUrl: string, count: number) {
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
