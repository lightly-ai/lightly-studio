import { randomUUID } from 'node:crypto';
import type { Locator, Page } from '@playwright/test';
import type { TagView, VideoView } from '#lib/api/lightly_studio_local/index.ts';
import type { VideosPage } from '../pages/videos-page';
import { expect, test as base } from '../utils';
import { youtubeVisVideosDataset } from './fixtures/youtubeVisVideosDataset';

const test = base.extend<{ savedTags: string[] }>({
    savedTags: async ({ page }, use) => {
        const urls: string[] = [];
        await use(urls);
        for (const url of urls) await expect(await page.request.delete(url)).toBeOK();
    }
});

test.use({ viewport: { width: 1280, height: 720 } });

function collectionUrl(page: Page) {
    const collectionId = new URL(page.url()).pathname.split('/').at(-2);
    return '/api/collections/' + collectionId;
}

async function members(page: Page, collection: string, tagId: string): Promise<string[]> {
    const response = await page.request.post(collection + '/video/sample_ids', {
        data: { filter: { sample_filter: { tag_ids: [tagId] } } }
    });
    await expect(response).toBeOK();
    return response.json();
}

async function save(panel: Locator, collection: string, count: number) {
    const name = 'videos-' + randomUUID();
    await panel.getByLabel('Result tag').fill(name);
    await panel.getByRole('button', { name: 'Save tag' }).click();
    await expect(
        panel.getByText(`Saved ${count} ${count === 1 ? 'video' : 'videos'} to ${name}.`)
    ).toBeVisible();
    const response = await panel
        .page()
        .request.get(collection.replace('/api/', '/api/v1/') + '/tags', { params: { name } });
    await expect(response).toBeOK();
    const tag: TagView = await response.json();
    return tag;
}

test('samples across video pages and saves the exact preview after a filter change', async ({
    page,
    videosPage,
    savedTags
}) => {
    const collection = collectionUrl(page);
    const panel = page.getByRole('region', { name: 'Sampling wizard' });
    const count = youtubeVisVideosDataset.defaultPageSize + 1;
    await page.getByTestId('side-panel-tabs-sampling').click();
    await expect(
        panel.getByText(`${youtubeVisVideosDataset.totalSamples} available`)
    ).toBeVisible();
    await panel.getByLabel('Number of videos').fill(String(count + 1));
    const source = await save(panel, collection, count + 1);
    savedTags.push(collection + '/tags/' + source.tag_id);
    const eligible = await members(page, collection, source.tag_id);
    expect(eligible).toHaveLength(count + 1);
    await panel.getByLabel('Close sampling wizard').click();
    await page.getByTestId('tag-actions-trigger-' + source.tag_id).press('Enter');
    await page.getByRole('button', { name: 'Filter to this tag and sample' }).press('Enter');
    await expect(panel.getByText(`${count + 1} available`)).toBeVisible();
    await expect(videosPage.getVideos()).toHaveCount(youtubeVisVideosDataset.defaultPageSize);
    await panel.getByLabel('Number of videos').fill(String(count));
    const pending = page.waitForResponse('**/sampling/preview');
    await panel.getByRole('button', { name: 'Preview', exact: true }).click();
    const response = await pending;
    expect(response.ok()).toBe(true);
    const ids: string[] = await response.json();
    expect(new Set(ids).size).toBe(count);
    expect(ids.every((id) => eligible.includes(id))).toBe(true);
    await videosPage.pressTag(source.name);
    await expect(
        panel.getByText(`${youtubeVisVideosDataset.totalSamples} available`)
    ).toBeVisible();
    await expect(panel.getByRole('status')).toHaveText('Preview ready');
    const snapshot = await save(panel, collection, count);
    savedTags.push(collection + '/tags/' + snapshot.tag_id);
    expect((await members(page, collection, snapshot.tag_id)).sort()).toEqual(ids.sort());
});

async function filterAirplanes(page: Page, videosPage: VideosPage) {
    const filtered = page.waitForResponse(
        (response) =>
            new URL(response.url()).pathname.endsWith('/video/') &&
            response.request().postDataJSON().filter.frame_annotation_filter?.annotation_label_ids
                ?.length > 0
    );
    await videosPage.clickLabel(youtubeVisVideosDataset.labels.airplane.name);
    const { data }: { data: VideoView[] } = await (await filtered).json();
    expect(data).toHaveLength(2);
    return data;
}

test('extends a filtered selection into a separate video tag', async ({
    page,
    videosPage,
    savedTags
}) => {
    const collection = collectionUrl(page);
    const data = await filterAirplanes(page, videosPage);
    const eligible = data.map((video) => video.sample_id);
    const created = page.waitForResponse(
        (response) => response.url().endsWith('/tags') && response.status() === 201
    );
    await videosPage.getVideoByIndex(0).click();
    await videosPage.createTag('kept-' + randomUUID());
    const source: TagView = await (await created).json();
    savedTags.push(collection + '/tags/' + source.tag_id);
    const kept = await members(page, collection, source.tag_id);
    expect(kept).toHaveLength(1);
    await page.getByTestId('side-panel-tabs-sampling').click();
    const panel = page.getByRole('region', { name: 'Sampling wizard' });
    await expect(panel.getByText('2 available')).toBeVisible();
    await panel.getByLabel('Extend an existing selection').check();
    await panel.getByRole('button', { name: 'Selection to extend' }).click();
    await page.getByRole('option', { name: source.name }).click();
    await expect(panel.getByText('1 video kept.')).toBeVisible();
    await panel.getByLabel('Additional videos').fill('1');
    const result = await save(panel, collection, 2);
    savedTags.push(collection + '/tags/' + result.tag_id);
    const ids = await members(page, collection, result.tag_id);
    expect(ids.sort()).toEqual(eligible.sort());
    expect(ids).toContain(kept[0]);
    expect(await members(page, collection, source.tag_id)).toEqual(kept);
});

test('saves the closest eligible video when the example is outside the filter', async ({
    page,
    videosPage,
    savedTags
}) => {
    const collection = collectionUrl(page);
    const created = page.waitForResponse(
        (response) => response.url().endsWith('/tags') && response.status() === 201
    );
    const bird = youtubeVisVideosDataset.labels.bird.name;
    await videosPage.clickLabel(bird);
    await expect(videosPage.getVideos()).toHaveCount(1);
    await videosPage.getVideoByIndex(0).click();
    await videosPage.createTag('example-' + randomUUID());
    const example: TagView = await (await created).json();
    savedTags.push(collection + '/tags/' + example.tag_id);
    await videosPage.clickLabel(bird);
    const candidates = await filterAirplanes(page, videosPage);
    const exampleIds = await members(page, collection, example.tag_id);
    expect(exampleIds).toHaveLength(1);
    expect(candidates.map((video) => video.sample_id)).not.toContain(exampleIds[0]);
    const closest = candidates.find((video) => video.file_name === '0ea68d418b.mp4');
    expect(closest).toBeDefined();
    await page.getByTestId('side-panel-tabs-sampling').click();
    const panel = page.getByRole('region', { name: 'Sampling wizard' });
    await panel.getByRole('button', { name: /Change goal/ }).click();
    await panel.getByRole('button', { name: /^Find more like my examples/ }).click();
    await panel.getByRole('button', { name: 'Example tag' }).click();
    await page.getByRole('option', { name: example.name }).click();
    await panel.getByLabel('Number of videos').fill('1');
    const pending = page.waitForResponse('**/sampling/preview');
    await panel.getByRole('button', { name: 'Preview', exact: true }).click();
    const response = await pending;
    expect(response.ok()).toBe(true);
    expect(response.request().postDataJSON().metadata_computations).toMatchObject([
        { kind: 'similarity', query_tag_id: example.tag_id }
    ]);
    const ids: string[] = await response.json();
    expect(ids).toEqual([closest?.sample_id]);
    const result = await save(panel, collection, 1);
    savedTags.push(collection + '/tags/' + result.tag_id);
    expect(await members(page, collection, result.tag_id)).toEqual(ids);
});
