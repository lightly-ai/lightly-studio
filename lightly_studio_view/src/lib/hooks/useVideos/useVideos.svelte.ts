import { getAllVideosInfiniteOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';

import { createInfiniteQuery, useQueryClient } from '@tanstack/svelte-query';
import { writable } from 'svelte/store';
import type {
    VideoFilter,
    VideoSortFieldExpr,
    VideoView
} from '#lib/api/lightly_studio_local/index.ts';
import { GRID_PAGE_SIZE } from '#lib/constants.ts';

export interface VideoGridParams {
    collection_id: string;
    filter: VideoFilter;
    text_embedding?: number[];
    sort_by?: VideoSortFieldExpr[] | null;
}

export function videoGridOptions({
    collection_id,
    filter,
    text_embedding,
    sort_by
}: VideoGridParams) {
    return getAllVideosInfiniteOptions({
        path: { collection_id },
        query: { limit: GRID_PAGE_SIZE },
        body: { filter, text_embedding, sort_by }
    });
}

export const useVideos = (getParams: () => VideoGridParams) => {
    const query = createInfiniteQuery(() => ({
        ...videoGridOptions(getParams()),
        getNextPageParam: (lastPage) => lastPage.nextCursor || undefined
    }));
    const client = useQueryClient();
    const refresh = () => {
        client.invalidateQueries({ queryKey: videoGridOptions(getParams()).queryKey });
    };

    const data = writable<VideoView[]>([]);
    const totalCount = writable(0);

    $effect(() => {
        if (query.isSuccess) {
            const videos = query.data.pages.flatMap((page) => page.data);
            data.set(videos);
            totalCount.set(query.data.pages[0].total_count);
        }
    });

    const loadMore = () => {
        if (query.hasNextPage && !query.isFetchingNextPage) {
            query.fetchNextPage();
        }
    };

    return {
        data,
        loadMore,
        query: query,
        refresh,
        totalCount
    };
};
