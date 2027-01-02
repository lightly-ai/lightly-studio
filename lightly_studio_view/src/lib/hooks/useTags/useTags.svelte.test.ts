import { waitFor } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as lightly_studio_local from '#lib/api/lightly_studio_local/index.ts';
import type { TagView } from '#lib/services/types.ts';
import { useGlobalStorage } from '../useGlobalStorage';
import { useTags } from './useTags';

vi.mock('#lib/hooks/index.ts', () => ({ usePostHog: () => ({ trackEvent: vi.fn() }) }));

type ReadTagsResult = Awaited<ReturnType<typeof lightly_studio_local.readTags>>;

const toResult = (collectionId: string) =>
    ({ data: [{ tag_id: `tag-${collectionId}`, name: collectionId }] as TagView[] }) as Extract<
        ReadTagsResult,
        { error: undefined }
    >;

describe('useTags with a collection that changes in place', () => {
    const readTags = vi.spyOn(lightly_studio_local, 'readTags');
    const loadedCollections = () => readTags.mock.calls.map(([{ path }]) => path.collection_id);
    const params = $state({ collectionId: 'a' });
    let cleanup: () => void;

    const setup = (autoLoad?: boolean) => {
        let hook!: ReturnType<typeof useTags>;
        cleanup = $effect.root(() => {
            hook = useTags({ collection_id: () => params.collectionId, autoLoad });
        });
        return hook;
    };
    const changeCollection = (collectionId: string) => {
        params.collectionId = collectionId;
        flushSync();
    };

    beforeEach(() => {
        params.collectionId = 'a';
        useGlobalStorage().tags.set({});
        readTags.mockReset();
        readTags.mockImplementation(async ({ path }) => toResult(path.collection_id));
    });

    afterEach(() => cleanup());

    it('loads each collection once and follows its tags and selection', async () => {
        const { tags, tagsSelected, setTagSelected } = setup();
        await waitFor(() => expect(get(tags)[0]?.tag_id).toBe('tag-a'));
        setTagSelected('tag-a', true);

        changeCollection('b');

        expect(get(tags)).toEqual([]);
        expect(get(tagsSelected)).toEqual(new Set());
        await waitFor(() => expect(get(tags)[0]?.tag_id).toBe('tag-b'));
        setTagSelected('tag-b', true);
        expect(get(tagsSelected)).toEqual(new Set(['tag-b']));
        expect(loadedCollections()).toEqual(['a', 'b']);
    });

    it('loads the new collection while the previous one still loads', async () => {
        const finishLoad: Record<string, () => void> = {};
        readTags.mockImplementation(async ({ path: { collection_id } }) => {
            await new Promise<void>((resolve) => (finishLoad[collection_id] = resolve));
            return toResult(collection_id);
        });
        const { tags, isLoading } = setup();

        changeCollection('b');
        finishLoad.a();
        await waitFor(() => expect(get(useGlobalStorage().tags).a).toHaveLength(1));

        expect(loadedCollections()).toEqual(['a', 'b']);
        expect(get(isLoading)).toBe(true);
        expect(get(tags)).toEqual([]);

        finishLoad.b();
        await waitFor(() => expect(get(isLoading)).toBe(false));
        expect(get(tags)[0].tag_id).toBe('tag-b');
    });

    it('keeps the error of the previous collection out of the new one', async () => {
        readTags.mockRejectedValueOnce(new Error('failed'));
        const { error } = setup();
        await waitFor(() => expect(get(error)?.message).toBe('failed'));

        changeCollection('b');

        expect(get(error)).toBeNull();
    });

    it('does not load without autoLoad', () => {
        setup(false);
        changeCollection('b');

        expect(readTags).not.toHaveBeenCalled();
    });
});
