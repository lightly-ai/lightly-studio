import { derived, get, type Readable } from 'svelte/store';
import {
    useAnnotationCollectionsFilter,
    useFiltersClearedSignal,
    useGlobalStorage,
    useImageFilters,
    useNamedFilters,
    useTags,
    useUnannotatedSamplesFilter,
    useVideoFramesBounds
} from '#lib/hooks/index.ts';
import { useDimensions } from '#lib/hooks/useDimensions/useDimensions.ts';
import { useVideoBounds } from '#lib/hooks/useVideosBounds/useVideosBounds.ts';
import { useEmbeddingFilterForImages } from '#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForImages.ts';
import { useEmbeddingFilterForVideos } from '#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForVideos.ts';
import { useEmbeddingFilterForAnnotations } from '#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForAnnotations.ts';
import { useEmbeddingFilterForMcapSequences } from '#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForMcapSequences.ts';
import { getPlotSelectionCount } from '#lib/hooks/useEmbeddingFilter/useEmbeddingPlotSelection.ts';
import { toParamGetter, toParamStore, type HookParam } from '#lib/hooks/hookParam/index.ts';

type Range = { min: number; max: number };
type RangeMap = Partial<Record<string, Range>>;
type Dimensions = Parameters<ReturnType<typeof useDimensions>['updateDimensionsValues']>[0];

interface FilterGroup {
    isActive: Readable<boolean>;
    clear: () => void;
}

interface GridFilterGroup extends FilterGroup {
    isShownOn: (grid: GridFlags) => boolean;
}

interface GridFlags {
    isCaptions?: boolean;
    isImages: boolean;
    isVideos: boolean;
    isVideoFrames: boolean;
    isMcapSequences?: boolean;
}

interface UseClearAllFiltersParams extends GridFlags {
    collectionId: string;
}

interface UseClearAllFiltersReturn {
    hasActiveFilters: Readable<boolean>;
    clearAllFilters: () => void;
}

/**
 * Tracks whether any sidebar filter of the current grid is active and resets all of
 * them at once.
 *
 * Covers tags, annotation classes and sources, numeric and categorical metadata,
 * dimensions, video and frame bounds, the embedding plot region, the confusion cell,
 * the query filter and the named filters, as far as the grid shows them. The sample
 * selection is kept.
 */
export function useClearAllFilters(
    params: HookParam<UseClearAllFiltersParams>
): UseClearAllFiltersReturn {
    const getParams = toParamGetter(params);
    const groups = useFilterGroups(
        typeof params === 'function' ? () => params().collectionId : params.collectionId
    );
    const { signalFiltersCleared } = useFiltersClearedSignal();
    return {
        hasActiveFilters: derived(
            [
                toParamStore(params),
                derived(
                    groups.map((group) => group.isActive),
                    (active) => active
                )
            ],
            ([$params, $active]) =>
                groups.some((group, index) => $active[index] && group.isShownOn($params))
        ),
        clearAllFilters: () => {
            const grid = getParams();
            groups.filter((group) => group.isShownOn(grid)).forEach((group) => group.clear());
            signalFiltersCleared();
        }
    };
}

// Each filter has the grids whose sidebar shows it.
function useFilterGroups(collectionId: HookParam<string>): GridFilterGroup[] {
    const { videoBounds, videoBoundsValues, updateVideoBoundsValues } = useVideoBounds();
    const frames = useVideoFramesBounds();
    const isImages = (grid: GridFlags) => grid.isImages;
    return [
        { ...useTagAndLabelFilters(collectionId, false), isShownOn: (grid) => !!grid.isCaptions },
        { ...useTagAndLabelFilters(collectionId), isShownOn: (grid) => !grid.isCaptions },
        { ...useEmbeddingPlotFilter(collectionId), isShownOn: (grid) => !grid.isCaptions },
        {
            ...useMetadataFilterGroup(),
            isShownOn: (grid) =>
                !!grid.isCaptions || grid.isImages || grid.isVideos || grid.isVideoFrames
        },
        { ...useDimensionsFilter(), isShownOn: isImages },
        { ...useAnnotationSourcesFilter(), isShownOn: isImages },
        { ...useConfusionCellAndQueryFilter(collectionId), isShownOn: isImages },
        { ...useNamedFilterGroup(collectionId, false), isShownOn: isImages },
        {
            ...useNamedFilterGroup(collectionId, true),
            isShownOn: (grid) => !!grid.isMcapSequences
        },
        {
            ...rangeFilter(videoBounds, videoBoundsValues, updateVideoBoundsValues),
            isShownOn: (grid) => grid.isVideos
        },
        {
            ...rangeFilter(
                frames.videoFramesBounds,
                frames.videoFramesBoundsValues,
                frames.updateVideoFramesBoundsValues
            ),
            isShownOn: (grid) => grid.isVideoFrames
        }
    ];
}

function useTagAndLabelFilters(collectionId: HookParam<string>, includeLabels = true): FilterGroup {
    const storage = useGlobalStorage();
    const { tagsSelected, clearTagsSelected } = useTags({
        collection_id: collectionId,
        autoLoad: false
    });
    const { includeUnannotatedSamples, setIncludeUnannotatedSamples } =
        useUnannotatedSamplesFilter();
    return {
        isActive: derived(
            [tagsSelected, storage.selectedAnnotationFilterIds, includeUnannotatedSamples],
            ([$tags, $labels, $includeUnannotated]) =>
                $tags.size > 0 || (includeLabels && ($labels.size > 0 || $includeUnannotated))
        ),
        clear: () => {
            clearTagsSelected();
            if (!includeLabels) return;
            storage.clearSelectedAnnotationFilterIds();
            setIncludeUnannotatedSamples(false);
        }
    };
}

function useMetadataFilterGroup(): FilterGroup {
    const storage = useGlobalStorage();
    const numeric = rangeFilter(
        storage.metadataBounds,
        storage.metadataValues,
        storage.updateMetadataValues
    );
    return {
        isActive: derived(
            [numeric.isActive, storage.categoricalMetadataValues],
            ([$numericActive, $categorical]) =>
                $numericActive || Object.values($categorical).some((values) => values.length > 0)
        ),
        clear: () => {
            numeric.clear();
            storage.updateCategoricalMetadataValues({});
        }
    };
}

function useDimensionsFilter(): FilterGroup {
    const { dimensionsBounds, dimensionsValues, updateDimensionsValues } = useDimensions();
    return {
        isActive: derived(
            [dimensionsBounds, dimensionsValues],
            ([$bounds, $values]) => !isSameDimensions($bounds, $values)
        ),
        clear: () => resetToBounds(dimensionsBounds, updateDimensionsValues)
    };
}

function useAnnotationSourcesFilter(): FilterGroup {
    const { selectedCollectionIds, collectionIdToName, setSelectedCollectionIds } =
        useAnnotationCollectionsFilter();
    return {
        isActive: derived([selectedCollectionIds, collectionIdToName], ([$selectedIds, $names]) =>
            Object.keys($names).some((id) => !$selectedIds.includes(id))
        ),
        clear: () => setSelectedCollectionIds(Object.keys(get(collectionIdToName)))
    };
}

function useEmbeddingPlotFilter(collectionId: HookParam<string>): FilterGroup {
    const { setRangeSelectionForCollection } = useGlobalStorage();
    const collectionIdStore = toParamStore(collectionId);
    const embeddingFilters = [
        useEmbeddingFilterForImages(collectionIdStore, setRangeSelectionForCollection),
        useEmbeddingFilterForVideos(collectionIdStore, setRangeSelectionForCollection),
        useEmbeddingFilterForAnnotations(collectionIdStore, setRangeSelectionForCollection),
        useEmbeddingFilterForMcapSequences(collectionIdStore, setRangeSelectionForCollection)
    ];
    return {
        isActive: derived(getPlotSelectionCount(collectionIdStore), ($count) => $count > 0),
        clear: () => embeddingFilters.forEach((filter) => filter.clearFilter())
    };
}

function useConfusionCellAndQueryFilter(collectionId: HookParam<string>): FilterGroup {
    const { filterParams, imageQueryExpression, updateConfusionCell, updateQueryExpr } =
        useImageFilters();
    const hasConfusionCell = derived(
        [filterParams, toParamStore(collectionId)],
        ([$params, $collectionId]) =>
            $params?.collection_id === $collectionId &&
            $params.mode === 'normal' &&
            !!$params.filters?.confusion_cell
    );
    return {
        isActive: derived(
            [hasConfusionCell, imageQueryExpression],
            ([$hasConfusionCell, $query]) => $hasConfusionCell || !!$query?.query_expr_str
        ),
        clear: () => {
            if (get(hasConfusionCell)) updateConfusionCell(null);
            updateQueryExpr(undefined);
        }
    };
}

function useNamedFilterGroup(
    collectionId: HookParam<string>,
    isMcapSequences: boolean
): FilterGroup {
    const { namedFilters, clearNamedFilters } = useNamedFilters({ collectionId, isMcapSequences });
    return {
        isActive: derived(namedFilters, ($filters) => Object.keys($filters).length > 0),
        clear: clearNamedFilters
    };
}

const rangeFilter = <T extends RangeMap>(
    bounds: Readable<T | null>,
    values: Readable<T | null>,
    update: (value: T) => void
): FilterGroup => ({
    isActive: derived([bounds, values], ([$bounds, $values]) =>
        isAnyRangeNarrowed($bounds, $values)
    ),
    clear: () => resetToBounds(bounds, update)
});

const isAnyRangeNarrowed = (bounds: RangeMap | null, values: RangeMap | null) =>
    !!bounds &&
    !!values &&
    Object.entries(values).some(([key, value]) => {
        const bound = bounds[key];
        return !!bound && !!value && (value.min > bound.min || value.max < bound.max);
    });

const isSameDimensions = (bounds: Dimensions | null, values: Dimensions | null) =>
    !bounds ||
    !values ||
    (bounds.min_width === values.min_width &&
        bounds.max_width === values.max_width &&
        bounds.min_height === values.min_height &&
        bounds.max_height === values.max_height);

const resetToBounds = <T extends object>(
    bounds: Readable<T | null>,
    update: (value: T) => void
) => {
    const value = get(bounds);
    if (value) update(structuredClone(value));
};
