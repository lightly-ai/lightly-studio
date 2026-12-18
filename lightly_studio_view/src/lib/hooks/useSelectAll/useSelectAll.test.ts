import { get, type Writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';

// `ids` controls the IDs the stubbed fetch modules return. `gate`, when set, holds the image fetch
// in flight until it resolves — letting a test interleave a store mutation with an unfinished fetch.
const fetchState = vi.hoisted(() => ({
    ids: ['s1', 's2', 's3'] as string[],
    gate: null as Promise<void> | null
}));

vi.mock('svelte-sonner', () => ({
    toast: { loading: vi.fn(), success: vi.fn(), error: vi.fn() }
}));
vi.mock('./fetchSampleIdsForImages', () => ({
    fetchSampleIdsForImages: vi.fn(async () => {
        if (fetchState.gate) await fetchState.gate;
        return fetchState.ids;
    })
}));
vi.mock('./fetchSampleIdsForVideos', () => ({
    fetchSampleIdsForVideos: vi.fn(() => Promise.resolve(fetchState.ids))
}));
vi.mock('./fetchSampleIdsForVideoFrames', () => ({
    fetchSampleIdsForVideoFrames: vi.fn(() => Promise.resolve(fetchState.ids))
}));
vi.mock('./fetchSampleIdsForAnnotations', () => ({
    fetchSampleIdsForAnnotations: vi.fn(() => Promise.resolve(fetchState.ids))
}));
vi.mock('./fetchSampleIdsForMcapSequences', () => ({
    fetchSampleIdsForMcapSequences: vi.fn(() => Promise.resolve(fetchState.ids))
}));

// Filter hooks are mocked with writable stores the tests drive directly; `getFrameFilter`
// is identity so the store value is the filter.
vi.mock('#lib/hooks/useImageFilters/useImageFilters.ts', async () => {
    const { writable } = await import('svelte/store');
    const imageFilter = writable<unknown>(null);
    const filterParams = writable<{ mode?: string }>({ mode: 'normal' });
    return { useImageFilters: () => ({ imageFilter, filterParams }) };
});
vi.mock('#lib/hooks/useVideoFilters/useVideoFilters.ts', async () => {
    const { writable } = await import('svelte/store');
    const videoFilter = writable<unknown>(null);
    return { useVideoFilters: () => ({ videoFilter }) };
});
vi.mock('#lib/hooks/useFramesFilter/useFramesFilter.ts', async () => {
    const { writable } = await import('svelte/store');
    const filterParams = writable<unknown>(null);
    return { useFramesFilter: () => ({ filterParams }) };
});
vi.mock('#lib/hooks/useFramesFilter/frameFilter.ts', () => ({
    getFrameFilter: (params: unknown) => params
}));
vi.mock('#lib/hooks/useAnnotationsFilter/useAnnotationsFilter.ts', async () => {
    const { writable } = await import('svelte/store');
    const annotationFilter = writable<unknown>(undefined);
    return { useSelectedAnnotationsFilter: () => ({ annotationFilter }) };
});

import { toast } from 'svelte-sonner';
import { useSelectAll } from './useSelectAll';
import { fetchSampleIdsForImages } from './fetchSampleIdsForImages';
import { fetchSampleIdsForVideos } from './fetchSampleIdsForVideos';
import { fetchSampleIdsForAnnotations } from './fetchSampleIdsForAnnotations';
import { fetchSampleIdsForMcapSequences } from './fetchSampleIdsForMcapSequences';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
import { useVideoFilters } from '#lib/hooks/useVideoFilters/useVideoFilters.ts';
import { useFramesFilter } from '#lib/hooks/useFramesFilter/useFramesFilter.ts';
import { useSelectedAnnotationsFilter } from '#lib/hooks/useAnnotationsFilter/useAnnotationsFilter.ts';
import { useMcapSequenceFilters } from '#lib/hooks/useMcapSequenceFilters/useMcapSequenceFilters.ts';
import {
    clearAnnotationPlotSelection,
    useAnnotationPlotSelection
} from '#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForAnnotations.ts';

const collectionId = 'collection-1';

// The mocks are writable, but the real (read-only) signatures hide `.set`; these casts reach it.
const imageFilterStore = () => useImageFilters().imageFilter as unknown as Writable<unknown>;
const imageParamsStore = () =>
    useImageFilters().filterParams as unknown as Writable<{ mode: string }>;
const videoFilterStore = () => useVideoFilters().videoFilter as unknown as Writable<unknown>;
const frameParamsStore = () => useFramesFilter().filterParams as unknown as Writable<unknown>;
const annotationFilterStore = () =>
    useSelectedAnnotationsFilter().annotationFilter as unknown as Writable<unknown>;

describe('useSelectAll', () => {
    let storage: ReturnType<typeof useGlobalStorage>;
    const sampleSnapshot = () => get(storage.getSelectAllSnapshot(collectionId));
    const annotationSnapshot = () => get(storage.getSelectAllAnnotationSnapshot(collectionId));

    it('uses the active video query for selection and the bulk action snapshot', async () => {
        const filter = {
            filter_type: 'video',
            sample_filter: {
                query_expr: { match_expr: { type: 'and', children: [] } }
            }
        };
        videoFilterStore().set(filter);

        await useSelectAll(collectionId, 'videos').handleSelectAll();

        expect(fetchSampleIdsForVideos).toHaveBeenCalledWith(collectionId, filter);
        expect(sampleSnapshot()?.filter).toEqual(filter);
    });

    beforeEach(() => {
        vi.clearAllMocks();
        storage = useGlobalStorage();
        // Reset the module singletons.
        storage.clearSelectedSamples(collectionId);
        storage.clearSelectedSampleAnnotationCrops(collectionId);

        fetchState.ids = ['s1', 's2', 's3'];
        fetchState.gate = null;
        imageParamsStore().set({ mode: 'normal' });
        imageFilterStore().set(null);
        videoFilterStore().set(null);
        frameParamsStore().set(null);
        annotationFilterStore().set(undefined);
        clearAnnotationPlotSelection(collectionId);
    });

    it('records the captured filter and size into the sample store (images)', async () => {
        const activeFilter = {
            filter_type: 'image',
            sample_filter: { tag_ids: ['t1'] }
        };
        imageFilterStore().set(activeFilter);

        await useSelectAll(collectionId, 'images').handleSelectAll();

        expect(sampleSnapshot()).toEqual({ filter: activeFilter, size: 3 });
        expect(annotationSnapshot()).toBeNull();
    });

    it('normalizes a no-filter select-all to a conditionless typed filter (videos)', async () => {
        videoFilterStore().set(null); // builder yields null → must normalize, not store null

        await useSelectAll(collectionId, 'videos').handleSelectAll();

        expect(sampleSnapshot()).toEqual({ filter: { filter_type: 'video' }, size: 3 });
    });

    it('captures the video_frame filter with its discriminator', async () => {
        const frameFilter = { filter_type: 'video_frame', frame_number: {} };
        frameParamsStore().set(frameFilter);

        await useSelectAll(collectionId, 'video_frames').handleSelectAll();

        expect(sampleSnapshot()).toEqual({ filter: frameFilter, size: 3 });
    });

    it('uses the MCAP sequence filter for selection and the bulk action snapshot', async () => {
        const { setCollectionId, updateTagIds } = useMcapSequenceFilters();
        setCollectionId(collectionId);
        updateTagIds(['tag-1']);
        const mcapFilter = { filter_type: 'mcap_sequence', sample_filter: { tag_ids: ['tag-1'] } };

        await useSelectAll(collectionId, 'mcap_sequences').handleSelectAll();

        expect(fetchSampleIdsForMcapSequences).toHaveBeenCalledWith(collectionId, mcapFilter);
        expect(get(storage.getSelectedSampleIds(collectionId))).toEqual(
            new Set(['s1', 's2', 's3'])
        );
        expect(sampleSnapshot()).toEqual({ filter: mcapFilter, size: 3 });
    });

    it('records the snapshot into the annotation store for the annotations grid', async () => {
        const annotationFilter = {
            filter_type: 'annotations',
            annotation_label_ids: ['a1']
        };
        annotationFilterStore().set(annotationFilter);

        await useSelectAll(collectionId, 'annotations').handleSelectAll();

        expect(annotationSnapshot()).toEqual({ filter: annotationFilter, size: 3 });
        expect(sampleSnapshot()).toBeNull();
    });

    it('limits an annotations select-all to the annotations picked in the plot', async () => {
        annotationFilterStore().set({ filter_type: 'annotations', annotation_label_ids: ['a1'] });
        useAnnotationPlotSelection().savePlotSelection({
            embeddingRegion: null,
            sampleIds: ['s1', 's2']
        });

        await useSelectAll(collectionId, 'annotations').handleSelectAll();

        const pickedFilter = {
            filter_type: 'annotations',
            annotation_label_ids: ['a1'],
            embedding_region: undefined,
            sample_ids: ['s1', 's2']
        };
        expect(fetchSampleIdsForAnnotations).toHaveBeenCalledWith(collectionId, pickedFilter);
        expect(annotationSnapshot()?.filter).toEqual(pickedFilter);
    });

    it('normalizes an empty annotations select-all to a conditionless typed filter', async () => {
        annotationFilterStore().set(undefined);

        await useSelectAll(collectionId, 'annotations').handleSelectAll();

        expect(annotationSnapshot()).toEqual({
            filter: { filter_type: 'annotations' },
            size: 3
        });
    });

    it('snapshots the filter captured at call time, not one changed mid-fetch', async () => {
        const originalFilter = {
            filter_type: 'image',
            sample_filter: { tag_ids: ['original'] }
        };
        imageFilterStore().set(originalFilter);

        // Hold the fetch open so the store can be mutated while it is still in flight.
        let releaseFetch!: () => void;
        fetchState.gate = new Promise<void>((resolve) => {
            releaseFetch = resolve;
        });

        const pending = useSelectAll(collectionId, 'images').handleSelectAll();

        // The user switches to a different filter before the fetch completes.
        imageFilterStore().set({ filter_type: 'image', sample_filter: { tag_ids: ['changed'] } });

        releaseFetch();
        await pending;

        // `resolveGrid` captured the filter synchronously, so the snapshot reflects the original
        // filter — not the value set mid-fetch.
        expect(sampleSnapshot()).toEqual({ filter: originalFilter, size: 3 });
    });

    it('shows an error toast and keeps the selection when the fetch fails', async () => {
        storage.toggleSampleSelection('selected-before', collectionId);
        imageFilterStore().set({ filter_type: 'image', sample_filter: { tag_ids: ['t1'] } });
        vi.mocked(fetchSampleIdsForImages).mockRejectedValueOnce(new Error('network down'));

        await useSelectAll(collectionId, 'images').handleSelectAll();

        expect(toast.error).toHaveBeenCalledWith('Failed to select all samples', expect.anything());
        // A failed fetch must not change the selection or leave a snapshot behind.
        expect(get(storage.getSelectedSampleIds(collectionId))).toEqual(
            new Set(['selected-before'])
        );
        expect(sampleSnapshot()).toBeNull();
    });

    it('writes no snapshot for classifier-mode images, clearing any prior one', async () => {
        // Normal-mode select-all writes a snapshot...
        imageFilterStore().set({ filter_type: 'image' });
        await useSelectAll(collectionId, 'images').handleSelectAll();
        expect(sampleSnapshot()).not.toBeNull();

        // ...a following classifier-mode select-all yields a null filter and must clear the prior
        // snapshot rather than leave it stale (`setAllSelectedSampleIds` doesn't invalidate it).
        imageParamsStore().set({ mode: 'classifier' });
        imageFilterStore().set(null);
        await useSelectAll(collectionId, 'images').handleSelectAll();

        expect(sampleSnapshot()).toBeNull();
    });
});
