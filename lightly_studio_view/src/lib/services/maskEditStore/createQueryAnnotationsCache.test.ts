import { QueryClient } from '@tanstack/svelte-query';
import { describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import {
    getAnnotationWithPayloadOptions,
    getFrameByIdOptions,
    readImageOptions
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQueryAnnotationsCache } from './createQueryAnnotationsCache';
import { segmentation } from './tests/maskEditStore.testHelpers';

interface SampleData {
    annotations: AnnotationView[];
}

const QUERY_KEY = ['sample', 'a'];
const OTHER_QUERY_KEY = ['sample', 'b'];
const OLD = { annotations: [segmentation('old', '1100')] };
const NEW = { annotations: [segmentation('new', '0011')] };

const flushPromises = () => new Promise<void>((resolve) => setTimeout(resolve, 0));
const selectAnnotations = (data: SampleData) => data.annotations;

/** A cache whose query answers each fetch with a promise that the test resolves. */
function setUpCache() {
    // Fresh data forever, so only a forced load fetches.
    const queryClient = new QueryClient({
        defaultOptions: { queries: { staleTime: Infinity } }
    });
    const fetches: PromiseWithResolvers<SampleData>[] = [];
    const queryFn = vi.fn(() => {
        const fetch = Promise.withResolvers<SampleData>();
        fetches.push(fetch);
        return fetch.promise;
    });
    const cache = createQueryAnnotationsCache(
        queryClient,
        { queryKey: QUERY_KEY, queryFn },
        selectAnnotations
    );
    const loadedAnnotations: AnnotationView[][] = [];
    cache.onLoaded(() => loadedAnnotations.push(cache.annotations()));
    /** Starts a load outside the cache, as a component's refetch would. */
    const startOtherLoad = () => {
        queryClient
            .fetchQuery({ queryKey: QUERY_KEY, queryFn, staleTime: 0 })
            .catch(() => undefined);
    };
    return { queryClient, queryFn, fetches, cache, loadedAnnotations, startOtherLoad };
}

describe('createQueryAnnotationsCache', () => {
    it('reads the annotations of its query from the cache', () => {
        const { queryClient, cache } = setUpCache();
        expect(cache.annotations()).toEqual([]);

        queryClient.setQueryData(QUERY_KEY, OLD);

        expect(cache.annotations()).toEqual(OLD.annotations);
    });

    it('has the loaded data when it reports a load', async () => {
        const { fetches, cache, loadedAnnotations } = setUpCache();

        cache.reload();
        await flushPromises();
        fetches[0].resolve(NEW);
        await flushPromises();

        expect(loadedAnnotations).toEqual([NEW.annotations]);
    });

    it('reloads a query that no component observes', async () => {
        const { queryClient, queryFn, fetches, cache } = setUpCache();
        queryClient.setQueryData(QUERY_KEY, OLD);

        cache.reload();
        await flushPromises();
        fetches[0].resolve(NEW);
        await flushPromises();

        expect(queryFn).toHaveBeenCalledOnce();
        expect(cache.annotations()).toEqual(NEW.annotations);
    });

    it('cancels a load in flight, so only the newer one reports', async () => {
        const { queryClient, fetches, cache, loadedAnnotations, startOtherLoad } = setUpCache();
        queryClient.setQueryData(QUERY_KEY, OLD);
        startOtherLoad();

        // The older fetch has returned, but its load ends only after the reload call, in a later
        // microtask. The reload must cancel it at once, so that it doesn't report.
        fetches[0].resolve(OLD);
        cache.reload();
        await flushPromises();
        fetches[1].resolve(NEW);
        await flushPromises();

        expect(loadedAnnotations).toEqual([NEW.annotations]);
    });

    it('cancels a load that ends while the reload cancels, so only the newer one reports', async () => {
        const { queryClient, fetches, cache, loadedAnnotations, startOtherLoad } = setUpCache();
        queryClient.setQueryData(QUERY_KEY, OLD);
        startOtherLoad();

        // A save response calls the reload from a microtask. This one runs after the older
        // fetch has returned but before its load ends.
        fetches[0].resolve(OLD);
        void Promise.resolve().then(() => cache.reload());
        await flushPromises();
        fetches[1].resolve(NEW);
        await flushPromises();

        expect(loadedAnnotations).toEqual([NEW.annotations]);
    });

    it('cancels also a first load without data', async () => {
        const { fetches, cache, loadedAnnotations, startOtherLoad } = setUpCache();
        startOtherLoad();

        cache.reload();
        fetches[0].resolve(OLD);
        await flushPromises();
        fetches[1].resolve(NEW);
        await flushPromises();

        expect(loadedAnnotations).toEqual([NEW.annotations]);
    });

    it('reports only successful loads of its own query', async () => {
        const { queryClient, fetches, cache, loadedAnnotations } = setUpCache();

        cache.reload();
        await flushPromises();
        fetches[0].reject(new Error('load failed'));
        await queryClient.fetchQuery({ queryKey: OTHER_QUERY_KEY, queryFn: () => NEW });
        queryClient.setQueryData(QUERY_KEY, NEW);
        await flushPromises();

        expect(loadedAnnotations).toEqual([]);
    });

    it('is loading while a load of its query is in flight', async () => {
        const { fetches, cache, startOtherLoad } = setUpCache();
        expect(cache.isLoading()).toBe(false);

        startOtherLoad();
        expect(cache.isLoading()).toBe(true);

        fetches[0].resolve(NEW);
        await flushPromises();
        expect(cache.isLoading()).toBe(false);
    });

    it('is loading while a load that it started is in flight', async () => {
        const { fetches, cache } = setUpCache();

        cache.reload();
        await flushPromises();
        expect(cache.isLoading()).toBe(true);

        fetches[0].resolve(NEW);
        await flushPromises();
        expect(cache.isLoading()).toBe(false);
    });

    it('stops reporting loads to an unsubscribed listener', async () => {
        const { fetches, cache } = setUpCache();
        const listener = vi.fn();
        const unsubscribe = cache.onLoaded(listener);

        unsubscribe();
        cache.reload();
        await flushPromises();
        fetches[0].resolve(NEW);
        await flushPromises();

        expect(listener).not.toHaveBeenCalled();
    });

    it('accepts the options of the three sample queries', () => {
        const queryClient = new QueryClient();
        const path = { sample_id: 'sample' };

        const caches = [
            createQueryAnnotationsCache(
                queryClient,
                readImageOptions({ path }),
                (image) => image.annotations
            ),
            createQueryAnnotationsCache(
                queryClient,
                getFrameByIdOptions({ path }),
                (frame) => frame.sample.annotations ?? []
            ),
            createQueryAnnotationsCache(
                queryClient,
                getAnnotationWithPayloadOptions({ path }),
                (annotationWithPayload) =>
                    annotationWithPayload ? [annotationWithPayload.annotation] : []
            )
        ];

        expect(caches.map((cache) => cache.annotations())).toEqual([[], [], []]);
    });
});
