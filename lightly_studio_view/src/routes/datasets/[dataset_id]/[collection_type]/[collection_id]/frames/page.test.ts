import { act, render, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
    getAllFrames,
    getMetadataInfo,
    getVideoFramesFieldsBounds,
    readTags
} from '#lib/api/lightly_studio_local/index.ts';
import { useTags } from '#lib/hooks/index.ts';
import FramesPageTestWrapper from './FramesPageTestWrapper.test.svelte';

const FRAMES_A = '11111111-1111-4111-8111-111111111111';
const FRAMES_B = '22222222-2222-4222-8222-222222222222';

const { collectionId } = await vi.hoisted(async () => {
    const { writable } = await import('svelte/store');
    return { collectionId: writable('') };
});
vi.mock('$app/state', async () => {
    const { fromStore } = await import('svelte/store');
    const route = fromStore(collectionId);
    return {
        page: {
            get params() {
                return { collection_id: route.current };
            }
        }
    };
});
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>()),
    getAllFrames: vi.fn(async () => ({ data: { data: [], total_count: 0 } })),
    getMetadataInfo: vi.fn(async () => ({ data: [] })),
    getVideoFramesFieldsBounds: vi.fn(async () => ({
        data: { frame_number: { min: 0, max: 9 } }
    })),
    readTags: vi.fn(async ({ path }) => ({ data: [{ tag_id: `tag-${path.collection_id}` }] }))
}));

describe('frames page', () => {
    beforeEach(() => {
        for (const id of [FRAMES_A, FRAMES_B]) {
            useTags({ collection_id: id, autoLoad: false }).setTagSelected(`tag-${id}`, true);
        }
        collectionId.set(FRAMES_A);
    });

    it('loads the filter data once for each collection that the route opens', async () => {
        render(FramesPageTestWrapper);
        await waitFor(() => expect(lastFrameRequest()).toEqual([FRAMES_A, [`tag-${FRAMES_A}`]]));

        await act(() => collectionId.set(FRAMES_B));
        await waitFor(() => expect(lastFrameRequest()).toEqual([FRAMES_B, [`tag-${FRAMES_B}`]]));

        const loadedCollections = (request: typeof readTags | typeof getMetadataInfo) =>
            vi.mocked(request).mock.calls.map(([{ path }]) => path.collection_id);
        expect(loadedCollections(readTags)).toEqual([FRAMES_A, FRAMES_B]);
        expect(loadedCollections(getMetadataInfo)).toEqual([FRAMES_A, FRAMES_B]);
        expect(getVideoFramesFieldsBounds).toHaveBeenCalledTimes(1);
    });
});

function lastFrameRequest() {
    const request = vi.mocked(getAllFrames).mock.calls.at(-1)?.[0];
    return [request?.path.video_frame_collection_id, request?.body?.filter?.sample_filter?.tag_ids];
}
