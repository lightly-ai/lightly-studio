import { addSampleIdsToTagId, createTag } from '#lib/api/lightly_studio_local/index.ts';
import type { TagView } from '#lib/services/types.ts';
import { toast } from 'svelte-sonner';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAddTagToSample } from './useAddTagToSample';

vi.mock('#lib/api/lightly_studio_local/index.ts', () => ({
    createTag: vi.fn(),
    addSampleIdsToTagId: vi.fn()
}));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const onRefetch = vi.fn();
const onTagsRefetch = vi.fn();
const setup = () =>
    useAddTagToSample({
        getCollectionId: () => 'collection-1',
        getSampleId: () => 'sample-1',
        onRefetch,
        onTagsRefetch
    });

const mockCreateTag = (result: { data?: unknown; error?: unknown }) =>
    vi.mocked(createTag).mockResolvedValue(result as Awaited<ReturnType<typeof createTag>>);

describe('useAddTagToSample', () => {
    beforeEach(() => vi.clearAllMocks());

    it('creates the tag with the sample in one request', async () => {
        mockCreateTag({ data: { tag_id: 'tag-1' } });

        await setup().createAndAdd(' New ');

        expect(createTag).toHaveBeenCalledExactlyOnceWith({
            path: { collection_id: 'collection-1' },
            body: { name: 'New', sample_ids: ['sample-1'] }
        });
        expect(addSampleIdsToTagId).not.toHaveBeenCalled();
        expect(onTagsRefetch).toHaveBeenCalledOnce();
        expect(onRefetch).toHaveBeenCalledOnce();
    });

    it('shows an error when the server refuses the new tag', async () => {
        mockCreateTag({ error: { error: 'You may not change these samples.' } });
        const { createAndAdd, busy } = setup();

        await createAndAdd('New');

        expect(toast.error).toHaveBeenCalledWith('Failed to add tag. Please try again.');
        expect(onTagsRefetch).not.toHaveBeenCalled();
        expect(get(busy)).toBe(false);
    });

    it('adds an existing tag to the sample', async () => {
        vi.mocked(addSampleIdsToTagId).mockResolvedValue({ data: true } as Awaited<
            ReturnType<typeof addSampleIdsToTagId>
        >);

        await setup().addExisting({ tag_id: 'tag-1' } as TagView);

        expect(addSampleIdsToTagId).toHaveBeenCalledExactlyOnceWith({
            path: { collection_id: 'collection-1', tag_id: 'tag-1' },
            body: { sample_ids: ['sample-1'] }
        });
        expect(onRefetch).toHaveBeenCalledOnce();
    });
});
