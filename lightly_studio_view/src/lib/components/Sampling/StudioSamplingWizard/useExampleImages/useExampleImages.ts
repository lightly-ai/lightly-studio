import { createQueries, createQuery } from '@tanstack/svelte-query';
import {
    countSamplingPreselectionOptions,
    hasEmbeddingsOptions
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';

interface UseExampleImagesParams {
    collection: () => string;
    getIds: () => string[];
}

interface UseExampleImagesReturn {
    readonly status: 'idle' | 'images-error' | 'loading-images' | 'empty' | 'unembedded' | 'ready';
    retry: () => Promise<void>;
}

export function useExampleImages({
    collection,
    getIds
}: UseExampleImagesParams): UseExampleImagesReturn {
    const model = createQuery(() => ({
        ...hasEmbeddingsOptions({ path: { collection_id: collection() } }),
        enabled: getIds().length > 0
    }));
    const members = createQueries(() => ({
        queries: getIds().map((tag_id) =>
            countSamplingPreselectionOptions({
                path: { collection_id: collection(), tag_id },
                body: { similarity_search: true }
            })
        )
    }));
    return {
        get status() {
            const { data: hasModel, isError } = model;
            const counts = members.map((query) => query.data);
            if (!getIds().length) return 'idle';
            if (isError || members.some((query) => query.isError)) return 'images-error';
            if (
                hasModel === undefined ||
                counts.length !== getIds().length ||
                counts.some((count) => !count)
            )
                return 'loading-images';
            if (counts.some((count) => !count?.retained)) return 'empty';
            if (
                !hasModel ||
                counts.some((count) => count && count.retained <= count.outside_filter)
            )
                return 'unembedded';
            return 'ready';
        },
        async retry() {
            await Promise.all([model.refetch(), ...members.map((query) => query.refetch())]);
        }
    };
}
