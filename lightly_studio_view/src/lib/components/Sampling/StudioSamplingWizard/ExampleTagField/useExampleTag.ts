import { useExampleImages } from '../useExampleImages';
import { derived, fromStore, toStore, type Readable } from 'svelte/store';
import type { SamplingTagList } from '../useSamplingRequest.svelte';

export function useExampleTag(
    collection: () => string,
    list: SamplingTagList,
    selected: () => string | undefined
) {
    const items = derived(list.tags, (tags) =>
        tags.map(({ tag_id, name }) => ({ value: tag_id, label: name }))
    );
    const selection = derived([items, toStore(selected)], ([items, chosen]) => ({
        items,
        chosen,
        value: items.find(({ value }) => value === chosen)?.value
    }));
    const listStatus = derived(
        [selection, list.isLoading, list.error],
        ([{ items, chosen, value }, loading, error]) => {
            if (loading) return 'loading-tags';
            if (error) return 'tags-error';
            if (!items.length) return 'no-tags';
            if (!chosen) return 'idle';
            if (!value) return 'missing';
        }
    );
    const tagId = fromStore(
        derived([selection, listStatus], ([{ value }, status]) => (status ? undefined : value))
    );
    const images = useExampleImages({
        collection,
        getIds: () => (tagId.current ? [tagId.current] : [])
    });
    const imageStatus = toStore(() => images.status);
    return derived(
        [selection, listStatus, imageStatus],
        ([{ items, value }, status, imageState]) => ({
            items,
            value,
            status: status ?? imageState,
            retry: status === 'tags-error' ? list.loadTags : images.retry
        })
    );
}

export type ExampleTagState =
    ReturnType<typeof useExampleTag> extends Readable<infer State> ? State : never;
