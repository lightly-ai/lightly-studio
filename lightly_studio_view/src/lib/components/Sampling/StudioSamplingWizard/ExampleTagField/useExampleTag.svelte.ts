import { createQuery } from '@tanstack/svelte-query';
import { fromStore } from 'svelte/store';
import { countSamplingPreselectionOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import type { SamplingTagList } from '../useSamplingRequest.svelte';

export function useExampleTag(
    collection: () => string,
    list: SamplingTagList,
    selected: () => string | undefined
) {
    const tags = fromStore(list.tags);
    const loading = fromStore(list.isLoading);
    const error = fromStore(list.error);
    const items = $derived(
        tags.current.map(({ tag_id, name }) => ({ value: tag_id, label: name }))
    );
    const chosen = $derived(selected());
    const tagId = $derived(items.find(({ value }) => value === chosen)?.value);
    const members = createQuery(() => ({
        ...countSamplingPreselectionOptions({
            path: { collection_id: collection(), tag_id: tagId ?? '' },
            body: {}
        }),
        enabled: !!tagId && !loading.current && !error.current
    }));
    const status = $derived.by(() => {
        if (loading.current) return 'loading-tags';
        if (error.current) return 'tags-error';
        if (!items.length) return 'no-tags';
        if (!chosen) return 'idle';
        if (!tagId) return 'missing';
        if (members.isFetching) return 'loading-images';
        if (members.isError) return 'images-error';
        if (!members.data) return 'loading-images';
        return members.data.retained > 0 ? 'ready' : 'empty';
    });
    function retry() {
        if (error.current) void list.loadTags();
        else void members.refetch();
    }
    return () => ({ status, items, value: tagId, retry });
}

export type ExampleTagState = ReturnType<ReturnType<typeof useExampleTag>>;
