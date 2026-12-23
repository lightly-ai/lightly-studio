import { get } from 'svelte/store';
import { describe, expect, it, vi } from 'vitest';
import { readTags } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { useDimensions } from '#lib/hooks/useDimensions/useDimensions.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { useTags } from '#lib/hooks/useTags/useTags.ts';
import type { LayoutLoadEvent } from './$types';
import { load, type LayoutLoadResult } from './+layout';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts');

describe('images/+layout.ts', () => {
    it('provides the filters that the image grid uses', async () => {
        // The tags never load, so the loader cannot remove the unknown tag from the selection.
        vi.mocked(readTags).mockReturnValue(new Promise<never>(() => {}));
        useTags({ collection_id: 'collection-1', autoLoad: false }).setTagsSelected(['tag-1']);
        useTags({ collection_id: 'collection-2', autoLoad: false }).setTagsSelected(['tag-2']);

        const result = (await load({
            params: { collection_id: 'collection-1' }
        } as LayoutLoadEvent)) as LayoutLoadResult;

        expect(get(result.samplesSelectedTagsIds)).toEqual(new Set(['tag-1']));
        expect(result.samplesDimensions).toBe(useDimensions().dimensionsValues);
        expect(result.samplesTextEmbedding).toBe(useGlobalStorage().textEmbedding);
    });
});
