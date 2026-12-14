import { createQuery } from '@tanstack/svelte-query';
import { derived, fromStore, toStore, type Readable } from 'svelte/store';
import { countSamplingPreselectionOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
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
    const members = createQuery(() => ({
        ...countSamplingPreselectionOptions({
            path: { collection_id: collection(), tag_id: tagId.current ?? '' },
            body: {}
        }),
        enabled: !!tagId.current
    }));
    const imageStatus = toStore(() => {
        if (members.isFetching) return 'loading-images';
        if (members.isError) return 'images-error';
        if (!members.data) return 'loading-images';
        return members.data.retained > 0 ? 'ready' : 'empty';
    });
    return derived([selection, listStatus, imageStatus], ([{ items, value }, status, images]) => ({
        items,
        value,
        status: status ?? images,
        retry: status === 'tags-error' ? list.loadTags : () => members.refetch()
    }));
}

export type ExampleTagState =
    ReturnType<typeof useExampleTag> extends Readable<infer State> ? State : never;
