import type { TagView as Tag } from '#lib/services/types.ts';
import { derived, get, readonly, writable, type Readable } from 'svelte/store';
import { readTags } from '#lib/api/lightly_studio_local/index.ts';
import { useGlobalStorage } from '../useGlobalStorage';
import { usePostHog } from '#lib/hooks/index.ts';
import {
    toParamGetter,
    toParamStore,
    watchParam,
    type HookParam
} from '#lib/hooks/hookParam/index.ts';
import { toggleTagSelection } from './toggleTagSelection';

interface UseTagsOptions {
    /** Pass a getter if the collection can change while the component lives. */
    collection_id: HookParam<string>;
    /** Whether to load the tags when the hook is created and when the collection changes. */
    autoLoad?: boolean;
}

interface UseTagsReturn {
    tags: Readable<Tag[]>;
    tagsSelected: Readable<Set<string>>;
    filterToTag: (tagId: string) => void;
    clearTagsSelected: () => void;
    clearTagSelected: (tagId: string) => void;
    setTagSelected: (tagId: string, isSelected: boolean) => void;
    /** Replaces the whole tag selection of the collection in one update and tracks each change. */
    setTagsSelected: (tagIds: string[]) => void;
    loadTags: () => Promise<void>;
    tagSelectionToggle: (tagId: string) => void;
    isLoading: Readable<boolean>;
    error: Readable<Error | null>;
}

/** The maximum page size of the tags endpoint. */
const TAGS_PAGE_SIZE = 100;

const tagsSelectedByCollection = writable<Record<string, Set<string>>>({});

/** The current tag selection of a collection, for callers that need a snapshot. */
export const getTagsSelected = (collectionId: string): Set<string> =>
    get(tagsSelectedByCollection)[collectionId] ?? new Set<string>();

export function useTags(options: UseTagsOptions): UseTagsReturn {
    const { collection_id: collectionIdParam, autoLoad = true } = options;
    const getCollectionId = toParamGetter(collectionIdParam);
    const collectionIdStore = toParamStore(collectionIdParam);
    const { tags: tagsData } = useGlobalStorage();
    const { trackEvent } = usePostHog();
    const loadByCollection = writable<Record<string, Promise<void> | null>>({});
    const errorByCollection = writable<Record<string, Error | null>>({});

    const setLoad = (collectionId: string, load: Promise<void> | null) =>
        loadByCollection.update((loads) => ({ ...loads, [collectionId]: load }));
    const setError = (collectionId: string, error: Error | null) =>
        errorByCollection.update((errors) => ({ ...errors, [collectionId]: error }));

    const loadTags = async () => {
        const collection_id = getCollectionId();
        if (!collection_id) return;
        const currentLoad = get(loadByCollection)[collection_id];
        if (currentLoad) return currentLoad;

        const load = readAllTags(collection_id)
            .then((allTags) => {
                setError(collection_id, null);
                const validTagIds = allTags.map((tag) => tag.tag_id);

                // Store tags by collection_id to prevent preloading from overwriting other collections' tags
                tagsData.update((tagsByCollection) => ({
                    ...tagsByCollection,
                    [collection_id]: allTags
                }));

                tagsSelectedByCollection.update((selectedByCollection) => {
                    const selected = selectedByCollection[collection_id] ?? new Set<string>();
                    const prunedSelected = new Set(
                        Array.from(selected).filter((tagId) => validTagIds.includes(tagId))
                    );

                    return {
                        ...selectedByCollection,
                        [collection_id]: prunedSelected
                    };
                });
            })
            .catch((err) => setError(collection_id, err as Error))
            .finally(() => setLoad(collection_id, null));
        setLoad(collection_id, load);

        return load;
    };

    if (autoLoad) watchParam(collectionIdParam, () => void loadTags());

    const forCollection = <T>(byCollection: Readable<Record<string, T>>) =>
        derived(
            [byCollection, collectionIdStore],
            ([$byCollection, $collectionId]) => $byCollection[$collectionId] as T | undefined
        );
    const tags = derived(forCollection(tagsData), ($tags) => $tags ?? []);
    const tagsSelectedForCollection = derived(
        forCollection(tagsSelectedByCollection),
        ($selected) => $selected ?? new Set<string>()
    );
    const isLoading = derived(forCollection(loadByCollection), ($load) => !!$load);
    const error = derived(forCollection(errorByCollection), ($error) => $error ?? null);

    const tagSelectionToggle = (tag_id: string) => {
        const collection_id = getCollectionId();
        toggleTagSelection({
            tagId: tag_id,
            collectionId: collection_id,
            currentSelected: get(tagsSelectedByCollection)[collection_id] ?? new Set<string>(),
            allTags: get(tagsData)[collection_id] ?? [],
            updateSelected: (collectionId, newSelected) => {
                tagsSelectedByCollection.update((selectedByCollection) => ({
                    ...selectedByCollection,
                    [collectionId]: newSelected
                }));
            },
            trackEvent
        });
    };

    const replaceTagsSelected = (tagIds: Iterable<string>) => {
        const collection_id = getCollectionId();
        tagsSelectedByCollection.update((selectedByCollection) => ({
            ...selectedByCollection,
            [collection_id]: new Set(tagIds)
        }));
    };

    const clearTagsSelected = () => replaceTagsSelected([]);

    const clearTagSelected = (tagId: string) => {
        const collection_id = getCollectionId();
        tagsSelectedByCollection.update((selectedByCollection) => {
            const selected = new Set(selectedByCollection[collection_id] ?? []);
            selected.delete(tagId);

            return {
                ...selectedByCollection,
                [collection_id]: selected
            };
        });
    };

    const setTagSelected = (tagId: string, isSelected: boolean) => {
        const collection_id = getCollectionId();
        tagsSelectedByCollection.update((selectedByCollection) => {
            const selected = new Set(selectedByCollection[collection_id] ?? []);
            if (isSelected) {
                selected.add(tagId);
            } else {
                selected.delete(tagId);
            }
            return {
                ...selectedByCollection,
                [collection_id]: selected
            };
        });
    };

    const setTagsSelected = (tagIds: string[]) => {
        const collection_id = getCollectionId();
        const previous = get(tagsSelectedByCollection)[collection_id] ?? new Set<string>();
        const next = new Set(tagIds);
        replaceTagsSelected(next);

        const tagNames = new Map(
            (get(tagsData)[collection_id] ?? []).map((tag) => [tag.tag_id, tag.name])
        );
        const track = (tagId: string, action: 'selected' | 'unselected') =>
            trackEvent('grid_filter_toggled', {
                collection_id,
                filter_type: 'tag',
                filter_value: tagNames.get(tagId) ?? tagId,
                action,
                active_count: next.size
            });
        next.forEach((tagId) => !previous.has(tagId) && track(tagId, 'selected'));
        previous.forEach((tagId) => !next.has(tagId) && track(tagId, 'unselected'));
    };

    return {
        tags: readonly(tags),
        loadTags,
        tagsSelected: readonly(tagsSelectedForCollection),
        tagSelectionToggle,
        setTagSelected,
        setTagsSelected,
        filterToTag: (tagId) => replaceTagsSelected([tagId]),
        clearTagsSelected,
        clearTagSelected,
        isLoading: readonly(isLoading),
        error
    };
}

/** Reads every tag of the collection. The endpoint returns at most `TAGS_PAGE_SIZE` tags per request. */
async function readAllTags(collectionId: string): Promise<Tag[]> {
    const allTags: Tag[] = [];
    for (let offset = 0; ; offset += TAGS_PAGE_SIZE) {
        const response = await readTags({
            path: { collection_id: collectionId },
            query: { offset, limit: TAGS_PAGE_SIZE }
        });
        if (response.error) throw response.error;
        const page = response.data ?? [];
        allTags.push(...page);
        if (page.length < TAGS_PAGE_SIZE) return allTags;
    }
}
