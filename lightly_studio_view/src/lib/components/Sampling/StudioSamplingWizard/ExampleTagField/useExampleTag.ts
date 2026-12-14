import { createQuery } from '@tanstack/svelte-query';
import { derived, fromStore, toStore, type Readable } from 'svelte/store';
import {
    countSamplingPreselectionOptions,
    hasEmbeddingsOptions
} from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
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
    const model = createQuery(() => ({
        ...hasEmbeddingsOptions({ path: { collection_id: collection() } }),
        enabled: !!tagId.current
    }));
    const members = createQuery(() => ({
        ...countSamplingPreselectionOptions({
            path: { collection_id: collection(), tag_id: tagId.current ?? '' },
            body: { similarity_search: true }
        }),
        enabled: !!tagId.current
    }));
    const imageStatus = toStore(() => {
        const { data: hasModel, isError: modelError } = model;
        const { data: counts, isError: countError } = members;
        if (modelError || countError) return 'images-error';
        if (hasModel === undefined || !counts) return 'loading-images';
        if (!counts.retained) return 'empty';
        return hasModel && counts.retained > counts.outside_filter ? 'ready' : 'unembedded';
    });
    const retryImages = () => Promise.all([model.refetch(), members.refetch()]);
    return derived([selection, listStatus, imageStatus], ([{ items, value }, status, images]) => ({
        items,
        value,
        status: status ?? images,
        retry: status === 'tags-error' ? list.loadTags : retryImages
    }));
}

export type ExampleTagState =
    ReturnType<typeof useExampleTag> extends Readable<infer State> ? State : never;
