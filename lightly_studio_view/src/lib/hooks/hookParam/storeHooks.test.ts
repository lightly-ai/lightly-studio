import { render, waitFor } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
    getFieldsBounds,
    getMetadataInfo,
    getVideoFramesFieldsBounds,
    readTags
} from '#lib/api/lightly_studio_local/index.ts';
import { useClearAllFilters } from '#lib/components/ClearAllFiltersButton/index.ts';
import { usePlotColorByType } from '#lib/components/PlotPanel/PlotColorByPopover/usePlotColorByType/usePlotColorByType.ts';
import {
    useGlobalStorage,
    useImageFilters,
    useMcapSequenceFilters,
    useMetadataFilters,
    useNamedFilters,
    useSelectAll,
    useSelectedAnnotationsFilter,
    useSelectionSummary,
    useTags,
    useVideoBounds,
    useVideoFramesBounds
} from '#lib/hooks/index.ts';
import type { GridType } from '#lib/types.ts';
import HookParamHost from './HookParamHost.test.svelte';

const imagesFetch = vi.hoisted(() => ({ current: Promise.resolve() }));

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>()),
    getFieldsBounds: vi.fn(async () => ({ data: { fps: { min: 0, max: 1 } } })),
    getMetadataInfo: vi.fn(async () => ({ data: [] })),
    getVideoFramesFieldsBounds: vi.fn(async () => ({
        data: { frame_number: { min: 0, max: LAST_FRAME } }
    })),
    readTags: vi.fn(async () => ({ data: [] }))
}));
vi.mock('#lib/hooks/useSelectAll/fetchSampleIdsForImages.ts', () => ({
    fetchSampleIdsForImages: async (collectionId: string) => {
        await imagesFetch.current;
        return [`image-of-${collectionId}`];
    }
}));
vi.mock('#lib/hooks/useSelectAll/fetchSampleIdsForAnnotations.ts', () => ({
    fetchSampleIdsForAnnotations: async (collectionId: string) => [`annotation-of-${collectionId}`]
}));

const A: string = '11111111-1111-4111-8111-111111111111';
const B: string = '22222222-2222-4222-8222-222222222222';
const LAST_FRAME = 9;
const NARROWED_FIRST_FRAME = 5;

function renderHook<Param, Hook>(param: Param, createHook: (getParam: () => Param) => Hook) {
    let hook!: Hook;
    const { rerender } = render(HookParamHost<Param, Hook>, {
        props: { param, createHook, onCreate: (created) => (hook = created) }
    });
    return { hook, changeParam: (next: Param) => rerender({ param: next }) };
}

describe('store hooks with a parameter that changes in place', () => {
    const storage = useGlobalStorage();

    beforeEach(() => vi.clearAllMocks());

    it('useMetadataFilters loads the metadata of each collection once', async () => {
        const { changeParam } = renderHook(A, useMetadataFilters);
        await changeParam(B);

        const loaded = vi.mocked(getMetadataInfo).mock.calls.map(([{ path }]) => path);
        expect(loaded).toEqual([{ collection_id: A }, { collection_id: B }]);
    });

    it('useMetadataFilters ignores a late response for the previous collection', async () => {
        const responses: Record<string, () => void> = {};
        vi.mocked(getMetadataInfo).mockImplementation((async ({
            path: { collection_id }
        }: Parameters<typeof getMetadataInfo>[0]) => {
            await new Promise<void>((resolve) => (responses[collection_id] = resolve));
            return { data: [{ name: collection_id, type: 'string' }] };
        }) as typeof getMetadataInfo);
        const { hook, changeParam } = renderHook(A, useMetadataFilters);
        await changeParam(B);
        const shownCollections = () => get(hook.metadataInfo).map(({ name }) => name);

        responses[B]();
        await waitFor(() => expect(shownCollections()).toEqual([B]));
        responses[A]();
        await new Promise((resolve) => setTimeout(resolve));

        expect(shownCollections()).toEqual([B]);
    });

    it('the bounds hooks do not load the bounds of a collection again', async () => {
        const videos = renderHook(A, useVideoBounds);
        const frames = renderHook(A, useVideoFramesBounds);
        await waitFor(() => {
            expect(get(videos.hook.videoBounds)).not.toBeNull();
            expect(get(frames.hook.videoFramesBounds)).not.toBeNull();
        });
        renderHook(A, useVideoBounds);
        renderHook(A, useVideoFramesBounds);

        expect(getFieldsBounds).toHaveBeenCalledTimes(1);
        expect(getVideoFramesFieldsBounds).toHaveBeenCalledTimes(1);
    });

    it('usePlotColorByType reads and writes the current collection', async () => {
        const { hook, changeParam } = renderHook(A, usePlotColorByType);
        hook.setSelectedColorByType('tags');
        await changeParam(B);
        expect(get(hook.selectedColorByType)).toBeNull();

        hook.setSelectedColorByType('metadata');

        expect(get(usePlotColorByType(A).selectedColorByType)).toBe('tags');
        expect(get(usePlotColorByType(B).selectedColorByType)).toBe('metadata');
    });

    it('useSelectedAnnotationsFilter follows the tags without loading them', async () => {
        useTags({ collection_id: B, autoLoad: false }).setTagSelected('tag-b', true);
        const { hook, changeParam } = renderHook(A, useSelectedAnnotationsFilter);
        expect(get(hook.annotationFilter)).toBeUndefined();

        await changeParam(B);

        expect(get(hook.annotationFilter)?.tag_ids).toEqual(['tag-b']);
        expect(readTags).not.toHaveBeenCalled();
    });

    it('useNamedFilters follows the collection and the grid', async () => {
        useImageFilters().updateFilterParams({ collection_id: A, mode: 'normal' });
        useMcapSequenceFilters().setCollectionId(B);
        const { hook, changeParam } = renderHook(
            { collectionId: A, isMcapSequences: false },
            (getParam) =>
                useNamedFilters({
                    collectionId: () => getParam().collectionId,
                    isMcapSequences: () => getParam().isMcapSequences
                })
        );
        hook.setNamedFilter('parity', ['even']);
        await changeParam({ collectionId: B, isMcapSequences: true });
        expect(get(hook.namedFilters)).toEqual({});

        hook.setNamedFilter('parity', ['odd']);

        expect(get(hook.namedFilters)).toEqual({ parity: ['odd'] });
        expect(
            get(useNamedFilters({ collectionId: A, isMcapSequences: false }).namedFilters)
        ).toEqual({ parity: ['even'] });
    });

    it('useSelectionSummary counts and clears the current collection', async () => {
        storage.setAllSelectedSampleIds(A, new Set(['a1']));
        storage.setAllSelectedSampleIds(B, new Set(['b1', 'b2']));
        const { hook, changeParam } = renderHook(A, useSelectionSummary);
        expect(get(hook.selectedCount)).toBe(1);

        await changeParam(B);
        expect(get(hook.selectedCount)).toBe(2);
        hook.clearSelection();

        expect(get(hook.selectedCount)).toBe(0);
        expect(get(storage.getSelectedSampleIds(A)).size).toBe(1);
    });

    it.each([
        ['another collection', B],
        ['the same collection', A]
    ])('useSelectAll selects annotations of %s while images load', async (_, nextId) => {
        let finishImagesFetch!: () => void;
        imagesFetch.current = new Promise((resolve) => (finishImagesFetch = resolve));
        storage.clearSelectedSamples(A);
        const { hook, changeParam } = renderHook(
            { collectionId: A, gridType: 'images' as GridType },
            (getParam) =>
                useSelectAll(
                    () => getParam().collectionId,
                    () => getParam().gridType
                )
        );
        const selectImages = hook.handleSelectAll();
        await changeParam({ collectionId: nextId, gridType: 'annotations' });
        await hook.handleSelectAll();
        finishImagesFetch();
        await selectImages;

        expect(get(storage.getSelectedSampleIds(A))).toEqual(new Set([`image-of-${A}`]));
        expect(get(storage.selectedSampleAnnotationCropIds)[nextId]).toEqual(
            new Set([`annotation-of-${nextId}`])
        );
        expect(readTags).not.toHaveBeenCalled();
    });

    it('useClearAllFilters checks and clears only the filters of the current grid', async () => {
        const frames = useVideoFramesBounds();
        const fullBounds = { frame_number: { min: 0, max: LAST_FRAME } };
        const narrowBounds = { frame_number: { min: NARROWED_FIRST_FRAME, max: LAST_FRAME } };
        frames.updateVideoFramesBounds(fullBounds);
        frames.updateVideoFramesBoundsValues(narrowBounds);
        const videosGrid = {
            collectionId: 'videos',
            isImages: false,
            isVideos: true,
            isVideoFrames: false
        };
        const { hook, changeParam } = renderHook(videosGrid, useClearAllFilters);
        expect(get(hook.hasActiveFilters)).toBe(false);
        hook.clearAllFilters();
        expect(get(frames.videoFramesBoundsValues)).toEqual(narrowBounds);

        await changeParam({
            collectionId: 'frames',
            isImages: false,
            isVideos: false,
            isVideoFrames: true
        });
        expect(get(hook.hasActiveFilters)).toBe(true);
        hook.clearAllFilters();

        expect(get(hook.hasActiveFilters)).toBe(false);
        expect(get(frames.videoFramesBoundsValues)).toEqual(fullBounds);
    });
});
