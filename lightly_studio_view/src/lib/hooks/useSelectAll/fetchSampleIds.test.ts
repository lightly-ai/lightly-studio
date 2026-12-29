import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { client } from '#lib/api/lightly_studio_local/client.gen.ts';
import type {
    AnnotationsFilter,
    ImageFilter,
    VideoFilter,
    VideoFrameFilter
} from '#lib/api/lightly_studio_local/index.ts';
import { fetchSampleIdsForAnnotations } from './fetchSampleIdsForAnnotations';
import { fetchSampleIdsForImages } from './fetchSampleIdsForImages';
import { fetchSampleIdsForVideoFrames } from './fetchSampleIdsForVideoFrames';
import { fetchSampleIdsForVideos } from './fetchSampleIdsForVideos';

const COLLECTION_ID = 'collection-1';

const sampleFilter = { tag_ids: ['tag-1'] };
const imageFilter: ImageFilter = {
    filter_type: 'image',
    sample_filter: sampleFilter
};
const videoFilter: VideoFilter = {
    filter_type: 'video',
    sample_filter: sampleFilter
};
const videoFrameFilter: VideoFrameFilter = {
    filter_type: 'video_frame',
    sample_filter: sampleFilter
};
const annotationsFilter: AnnotationsFilter = {
    filter_type: 'annotations',
    annotation_label_ids: ['label-1']
};

const testCases = [
    {
        name: 'images',
        fetchSampleIds: () => fetchSampleIdsForImages(COLLECTION_ID, imageFilter),
        path: '/api/collections/collection-1/images/sample_ids',
        body: { filters: imageFilter }
    },
    {
        name: 'videos',
        fetchSampleIds: () => fetchSampleIdsForVideos(COLLECTION_ID, videoFilter),
        path: '/api/collections/collection-1/video/sample_ids',
        body: { filter: videoFilter }
    },
    {
        name: 'video frames',
        fetchSampleIds: () => fetchSampleIdsForVideoFrames(COLLECTION_ID, videoFrameFilter),
        path: '/api/collections/collection-1/frame/sample_ids',
        body: { filter: videoFrameFilter }
    },
    {
        name: 'annotations',
        fetchSampleIds: () => fetchSampleIdsForAnnotations(COLLECTION_ID, annotationsFilter),
        path: '/api/collections/collection-1/annotations/sample_ids',
        body: { filters: annotationsFilter }
    }
];

const originalConfig = client.getConfig();
const fetchStub = vi.fn<(request: Request) => Promise<Response>>();

describe.each(testCases)('fetch sample ids for $name', ({ fetchSampleIds, path, body }) => {
    beforeEach(() => {
        fetchStub.mockReset();
        vi.stubGlobal('fetch', fetchStub);
        client.setConfig({ baseUrl: 'http://localhost' });
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        client.setConfig(originalConfig);
    });

    it('requests the sample ids of the collection with the filter', async () => {
        fetchStub.mockResolvedValue(Response.json(['s1', 's2']));

        expect(await fetchSampleIds()).toEqual(['s1', 's2']);

        const request = fetchStub.mock.calls[0][0];
        expect(new URL(request.url).pathname).toBe(path);
        expect(await request.json()).toEqual(body);
    });

    it('rejects when the server refuses the request', async () => {
        fetchStub.mockResolvedValue(Response.json({ error: 'Refused.' }, { status: 400 }));

        await expect(fetchSampleIds()).rejects.toThrow('Refused.');
    });
});
