import { get } from 'svelte/store';
import { toast } from 'svelte-sonner';
import type { GridType } from '#lib/types.ts';
import type { TagByFilterBody } from '#lib/api/lightly_studio_local/index.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { toParamGetter, type HookParam } from '#lib/hooks/hookParam/index.ts';
import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
import { useVideoFilters } from '#lib/hooks/useVideoFilters/useVideoFilters.ts';
import { useFramesFilter } from '#lib/hooks/useFramesFilter/useFramesFilter.ts';
import { getFrameFilter } from '#lib/hooks/useFramesFilter/frameFilter.ts';
import { useSelectedAnnotationsFilter } from '#lib/hooks/useAnnotationsFilter/useAnnotationsFilter.ts';
import { useAnnotationPlotSelection } from '#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForAnnotations.ts';
import { useMcapSequenceFilters } from '#lib/hooks/useMcapSequenceFilters/useMcapSequenceFilters.ts';
import { fetchSampleIdsForImages } from './fetchSampleIdsForImages';
import { fetchSampleIdsForVideos } from './fetchSampleIdsForVideos';
import { fetchSampleIdsForVideoFrames } from './fetchSampleIdsForVideoFrames';
import { fetchSampleIdsForAnnotations } from './fetchSampleIdsForAnnotations';
import { fetchSampleIdsForMcapSequences } from './fetchSampleIdsForMcapSequences';

type SnapshotFilter = TagByFilterBody['filter'];

/** Discriminator for each by-filter-taggable grid, used to normalize a no-condition select-all. */
const GRID_FILTER_TYPE = {
    images: 'image',
    videos: 'video',
    video_frames: 'video_frame',
    annotations: 'annotations',
    mcap_sequences: 'mcap_sequence'
} as const satisfies Partial<Record<GridType, SnapshotFilter['filter_type']>>;

export function useSelectAll(
    collectionIdParam: HookParam<string>,
    gridTypeParam: HookParam<GridType>
) {
    const {
        setAllSelectedSampleIds,
        setAllSelectedAnnotationCropIds,
        setSelectAllSnapshot,
        setSelectAllAnnotationSnapshot,
        clearSelectAllSnapshot,
        clearSelectAllAnnotationSnapshot
    } = useGlobalStorage();
    const { imageFilter, filterParams: imageFilterParams } = useImageFilters();
    const { videoFilter } = useVideoFilters();
    const { filterParams: frameFilterParams } = useFramesFilter();
    const { annotationFilter } = useSelectedAnnotationsFilter(collectionIdParam);
    const { annotationPlotRegion, annotationPlotPickedSampleIds } = useAnnotationPlotSelection();
    const { mcapSequenceFilter } = useMcapSequenceFilters();

    const loadingCollectionIds = new Set<string>();

    // A lasso is geometry; the backend resolves it to sample ids when fetching /
    // tagging, so select-all carries the region, not a list. Picks are a list.
    const getAnnotationFilterWithPlotSelection = () => {
        const plotRegion = get(annotationPlotRegion);
        const pickedSampleIds = get(annotationPlotPickedSampleIds);
        const hasPickedSampleIds = pickedSampleIds.length > 0;
        if (plotRegion === null && !hasPickedSampleIds) {
            return get(annotationFilter);
        }
        return {
            ...get(annotationFilter),
            filter_type: GRID_FILTER_TYPE.annotations,
            embedding_region: plotRegion ?? undefined,
            sample_ids: hasPickedSampleIds ? pickedSampleIds : undefined
        };
    };

    /**
     * Resolve this grid's filter once, returning both the ID fetch and the filter to snapshot. The
     * raw filter is captured synchronously (the `fetchIds` thunk closes over it), so the fetch and
     * the snapshot can't diverge if the user changes the filter mid-fetch. `snapshotFilter` is
     * `null` to force the ID path; otherwise the builder's filter is spread and stamped with its
     * `filter_type` discriminant — a `null`/`undefined` filter collapses to a conditionless typed
     * one, matching everything.
     */
    const resolveGrid = (
        collectionId: string,
        gridType: GridType
    ): {
        snapshotFilter: SnapshotFilter | null;
        fetchIds: () => Promise<string[]>;
    } => {
        switch (gridType) {
            case 'images': {
                const filter = get(imageFilter);
                // A null image filter in classifier mode is selection-driven, not "no conditions";
                // a conditionless filter would tag every image, so force the ID path.
                const isClassifier = get(imageFilterParams).mode === 'classifier';
                return {
                    snapshotFilter: isClassifier
                        ? null
                        : { ...filter, filter_type: GRID_FILTER_TYPE.images },
                    fetchIds: () => fetchSampleIdsForImages(collectionId, filter)
                };
            }
            case 'videos': {
                const filter = get(videoFilter);
                return {
                    snapshotFilter: { ...filter, filter_type: GRID_FILTER_TYPE.videos },
                    fetchIds: () => fetchSampleIdsForVideos(collectionId, filter)
                };
            }
            case 'video_frames': {
                const filter = getFrameFilter(get(frameFilterParams));
                return {
                    snapshotFilter: { ...filter, filter_type: GRID_FILTER_TYPE.video_frames },
                    fetchIds: () => fetchSampleIdsForVideoFrames(collectionId, filter)
                };
            }
            case 'annotations': {
                const filter = getAnnotationFilterWithPlotSelection();
                return {
                    snapshotFilter: { ...filter, filter_type: GRID_FILTER_TYPE.annotations },
                    fetchIds: () => fetchSampleIdsForAnnotations(collectionId, filter)
                };
            }
            case 'mcap_sequences': {
                const filter = get(mcapSequenceFilter);
                return {
                    snapshotFilter: { ...filter, filter_type: GRID_FILTER_TYPE.mcap_sequences },
                    fetchIds: () => fetchSampleIdsForMcapSequences(collectionId, filter)
                };
            }
            default:
                return { snapshotFilter: null, fetchIds: () => Promise.resolve([]) };
        }
    };

    const handleSelectAll = async () => {
        const collectionId = toParamGetter(collectionIdParam)();
        const gridType = toParamGetter(gridTypeParam)();
        if (loadingCollectionIds.has(collectionId)) return;
        loadingCollectionIds.add(collectionId);

        const toastId = toast.loading('Selecting all samples...');

        try {
            const { snapshotFilter, fetchIds } = resolveGrid(collectionId, gridType);
            const sampleIds = await fetchIds();
            const isAnnotation = gridType === 'annotations';

            if (isAnnotation) {
                setAllSelectedAnnotationCropIds(collectionId, new Set(sampleIds));
            } else {
                setAllSelectedSampleIds(collectionId, new Set(sampleIds));
            }

            // `setAll…` never invalidates, so set or clear the snapshot here explicitly. A `null`
            // filter (e.g. classifier mode) must *clear* a prior snapshot, not leave it stale — only
            // a later manual edit invalidates otherwise.
            const setSnapshot = isAnnotation
                ? setSelectAllAnnotationSnapshot
                : setSelectAllSnapshot;
            const clearSnapshot = isAnnotation
                ? clearSelectAllAnnotationSnapshot
                : clearSelectAllSnapshot;
            if (snapshotFilter !== null) {
                setSnapshot(collectionId, { filter: snapshotFilter, size: sampleIds.length });
            } else {
                clearSnapshot(collectionId);
            }

            toast.success(`${sampleIds.length} samples selected`, { id: toastId });
        } catch {
            toast.error('Failed to select all samples', { id: toastId });
        } finally {
            loadingCollectionIds.delete(collectionId);
        }
    };

    return { handleSelectAll };
}
