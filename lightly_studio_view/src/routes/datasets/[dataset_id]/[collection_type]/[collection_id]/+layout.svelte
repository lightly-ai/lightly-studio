<script lang="ts">
    import { browser } from '$app/env';
    import { page } from '$app/state';
    import {
        Button,
        CombinedMetadataDimensionsFilters,
        DatasetGridHeader,
        Footer,
        LabelsMenu,
        Onboarding,
        PanelTitleBar,
        SelectionPill,
        ShowFiltersButton,
        TagsMenu
    } from '#lib/components/index.ts';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';
    import { SidePanelTabs } from '#lib/components/index.ts';
    import Separator from '#lib/components/ui/separator/separator.svelte';
    import Filter from '@lucide/svelte/icons/filter';
    import GripVertical from '@lucide/svelte/icons/grip-vertical';
    import PanelLeftClose from '@lucide/svelte/icons/panel-left-close';
    import { onDestroy, onMount } from 'svelte';
    import { afterNavigate, goto } from '$app/navigation';
    import { get, toStore } from 'svelte/store';
    import { Header } from '#lib/components/index.ts';
    import MenuDialogHost from '#lib/components/Header/MenuDialogHost.svelte';

    import { useHasEmbeddings } from '#lib/hooks/useHasEmbeddings/useHasEmbeddings.ts';
    import { useHideAnnotations } from '#lib/hooks/useHideAnnotations.ts';
    import {
        setAnnotationClasses,
        setAnnotationSourceDataset,
        useMcapSequenceAnnotationCounts,
        useMcapSequenceFilters,
        useUnannotatedSampleCount,
        useUnannotatedSamplesFilter
    } from '#lib/hooks/index.ts';
    import { useAnnotationLabels } from '#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts';
    import { useAnnotationsFilter } from '#lib/hooks/useAnnotationsFilter/useAnnotationsFilter.ts';
    import AnnotationCollectionsMenu from '#lib/components/AnnotationCollectionsMenu/AnnotationCollectionsMenu.svelte';
    import { useDimensions } from '#lib/hooks/useDimensions/useDimensions.ts';
    import {
        isAnnotationDetailsRoute,
        isAnnotationsRoute,
        isCaptionsRoute,
        isFrameDetailsRoute,
        isSampleDetailsRoute,
        isImagesRoute,
        isMcapSequencesRoute,
        isPointCloudLabelingRoute,
        isEvaluationCompareRoute,
        isVideoFramesRoute,
        isVideosRoute,
        isGroupsRoute,
        isGroupDetailsRoute,
        isVideoDetailsRoute,
        routeHelpers
    } from '#lib/routes.ts';
    import type { GridType } from '#lib/types.ts';
    import type { CategoricalMetadataValue } from '#lib/services/types.ts';
    import type { MetadataValueCountsFilter } from '#lib/hooks/index.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.js';
    import QueryControl from '#lib/components/QueryControl/QueryControl.svelte';
    import { PaneGroup, Pane, PaneResizer } from 'paneforge';
    import { useVideoAnnotationCounts } from '#lib/hooks/useVideoAnnotationsCount/useVideoAnnotationsCount.js';
    import {
        createMetadataFilters,
        useMetadataFilters
    } from '#lib/hooks/useMetadataFilters/useMetadataFilters.js';
    import { useVideoFrameAnnotationCounts } from '#lib/hooks/useVideoFrameAnnotationsCount/useVideoFrameAnnotationsCount.js';
    import { useVideoFramesBounds } from '#lib/hooks/useVideoFramesBounds/useVideoFramesBounds.js';
    import { useVideoBounds } from '#lib/hooks/useVideosBounds/useVideosBounds.js';
    import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
    import { useVideoFilters } from '#lib/hooks/useVideoFilters/useVideoFilters.ts';
    import { AnnotationCountMode, SampleType } from '#lib/api/lightly_studio_local/types.gen.ts';
    import type { AnnotationsFilter } from '#lib/api/lightly_studio_local/types.gen.ts';
    import { useAnnotationCollectionsFilter } from '#lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter.ts';
    import type { CategoryCount } from '#lib/components/BarChart/index.ts';
    import { selectCategoricalMetadataKeys } from './metadataDistributionSource';
    import { buildImageAnnotationCountsFilter } from './imageAnnotationCountsFilter';
    import { buildVideoAnnotationCountsFilter } from './videoAnnotationCountsFilter';
    import { buildVideoFrameAnnotationCountsFilter } from '#lib/utils/buildAnnotationCountsFilters.ts';
    import EmbeddingSelectionFilterItem from '#lib/components/EmbeddingSelectionFilterItem/EmbeddingSelectionFilterItem.svelte';
    import ConfusionCellFilterItem from '#lib/components/ConfusionCellFilterItem/index.ts';
    import ClearAllFiltersButton from '#lib/components/ClearAllFiltersButton/index.ts';
    import { NamedFiltersSlot } from '#lib/extensions/index.ts';
    import {
        useSelectionSummary,
        useImageAnnotationCounts,
        usePostHog,
        useFeatureFlags,
        useSeedAnnotationSourceFilter
    } from '#lib/hooks/index.ts';
    import { useSelectAll } from '#lib/hooks/useSelectAll/useSelectAll.ts';
    import { isEditableTarget, isSelectAllShortcut } from './selectAllShortcut';
    import { gridTypeOfRoute } from './gridTypeOfRoute';
    import { shutdownMaskRendererPool } from '#lib/workers/maskRendererPool.ts';
    import {
        GRID_IMAGE_SEARCH_DROP_EVENT,
        type GridItemDragData
    } from '#lib/components/GridItem/index.ts';
    import { readAnnotationEmbedding } from '#lib/api/lightly_studio_local/sdk.gen.ts';
    import { useSearchEmbedding } from '#lib/hooks/useSearchEmbedding/useSearchEmbedding.ts';
    import { useEvaluationRuns } from '#lib/hooks/useEvaluationRuns/useEvaluationRuns.ts';
    import { clearAnnotationPlotSelection } from '#lib/hooks/useEmbeddingFilter/useEmbeddingFilterForAnnotations.ts';
    import { EMPTY_PLOT_SELECTION } from '#lib/hooks/useEmbeddingFilter/useEmbeddingPlotSelection.ts';
    import { useCreateClassifiersPanel } from '#lib/hooks/useClassifiers/useCreateClassifiersPanel.ts';
    import { useRefineClassifiersPanel } from '#lib/hooks/useClassifiers/useRefineClassifiersPanel.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import { isPanelVisible } from './panelVisibility';
    import { useOnboarding } from '#lib/hooks/index.ts';
    import { getLightlyEnterpriseSession } from '#lib/hooks/useAuth/getLightlyEnterpriseSession/getLightlyEnterpriseSession.ts';
    import { provideImagePreviewOrder } from '#lib/contexts/ImagePreviewOrder.ts';
    const { data, children } = $props();
    provideImagePreviewOrder();
    const {
        collection,
        globalStorage: { setLastGridType, clearSelectedSamples, clearSelectedSampleAnnotationCrops }
    } = $derived(data);

    const { trackEvent } = usePostHog();
    const { featureFlags, ready: featureFlagsReady } = useFeatureFlags();
    let featuresLoaded = $state(false);
    const onboardingEnabled = $derived(
        featuresLoaded &&
            $featureFlags.includes('onboarding') &&
            collection.sample_type === 'image' &&
            !getLightlyEnterpriseSession()
    );
    const { isCreateClassifiersPanelOpen } = useCreateClassifiersPanel();
    const { isRefineClassifiersPanelOpen } = useRefineClassifiersPanel();

    // The dataset ID actually contains the collection ID.
    const datasetId = $derived(page.params.dataset_id!);
    const collectionId = $derived(page.params.collection_id!);
    const collectionIdStore = toStore(() => collectionId);

    const { selectedCount, clearSelection } = useSelectionSummary(() => collectionId);

    // Use hideAnnotations hook
    const { handleKeyEvent } = useHideAnnotations();

    const {
        retrieveParentCollection,
        collections,
        activePanel,
        setActivePanel,
        filterPanelCollapsed,
        toggleFilterPanelCollapsed,
        filteredSampleCount,
        filteredCaptionCount,
        filteredAnnotationCount,
        // Sourced from the stable singleton (not `$derived(data)`) so `search`, created once below,
        // captures a store reference that never goes stale.
        textEmbedding
    } = useGlobalStorage();

    const evaluationRunsQuery = useEvaluationRuns(() => ({ datasetId: collection.dataset_id }));
    const evaluationRuns = $derived(evaluationRunsQuery.data ?? []);

    const parentCollection = $derived.by(() =>
        retrieveParentCollection($collections, collectionId)
    );

    const isImages = $derived(isImagesRoute(page.route.id));
    // Evaluation is currently supported for image collections only. The panel is
    // reachable even with zero runs so users can trigger the first one from the GUI.
    const supportsEvaluation = $derived(isImages);
    const isVideos = $derived(isVideosRoute(page.route.id));
    const supportsSampling = $derived(
        (isImages || isVideos) && hasMinimumRole(getLightlyEnterpriseSession()?.user.role, 'editor')
    );
    const isGroups = $derived(isGroupsRoute(page.route.id));
    const isGroupDetails = $derived(isGroupDetailsRoute(page.route.id));
    const isAnnotations = $derived(isAnnotationsRoute(page.route.id));
    const isSampleDetails = $derived(isSampleDetailsRoute(page.route.id));
    const isAnnotationDetails = $derived(isAnnotationDetailsRoute(page.route.id));
    const isFrameDetails = $derived(isFrameDetailsRoute(page.route.id));
    const isCaptions = $derived(isCaptionsRoute(page.route.id));
    // Captions list the parent collection's samples, so their tags and metadata filters use that collection.
    const metadataCollectionId = $derived(
        isCaptions ? (collection.parent_collection_id ?? collectionId) : collectionId
    );
    const isVideoFrames = $derived(isVideoFramesRoute(page.route.id));
    const isVideoDetails = $derived(isVideoDetailsRoute(page.route.id));
    const isPointClouds = $derived(isMcapSequencesRoute(page.route.id));
    const isPointCloudLabeling = $derived(isPointCloudLabelingRoute(page.route.id));
    const isEvaluationCompare = $derived(isEvaluationCompareRoute(page.route.id));
    const breadcrumbReplacesTopMenu = $derived(
        isSampleDetails ||
            isAnnotationDetails ||
            isGroupDetails ||
            isFrameDetails ||
            isPointCloudLabeling
    );
    // The distribution panel is available on the images and videos grids.
    const supportsDistribution = $derived(isImages || isVideos);
    const supportsQuery = $derived(isImages || isVideos);
    const canSelectAll = $derived(
        isImages || isVideos || isVideoFrames || isAnnotations || isPointClouds
    );
    const showAnnotationVisibilityToggle = $derived(
        isAnnotations || isImages || isVideos || isVideoFrames
    );

    let gridType = $state<GridType>('images');
    let lastCollectionId: string | null = null;

    // Select-all hook
    const { handleSelectAll } = useSelectAll(
        () => collectionId,
        () => gridType
    );

    function handleSelectAllKeydown(event: KeyboardEvent) {
        if (isEditableTarget(event.target) || !isSelectAllShortcut(event)) return;
        if (!canSelectAll) return;

        event.preventDefault();
        handleSelectAll();
    }

    // Instantiate once (not `$derived`) so the active search survives collection changes: the image
    // and annotation tabs are separate collections, and re-creating the hook per collection would
    // reset the preview chip. `collectionId` is read lazily via the getter when a request fires.
    const search = useSearchEmbedding({
        getCollectionId: () => collectionId,
        embedding: textEmbedding
    });
    const searchImage = search.image;
    const searchPending = search.isPending;

    // Copy a blob object URL into an independent one the caller owns. Used for annotation crop
    // previews, whose source URL is owned by the annotation grid tile and revoked when that grid
    // unmounts (e.g. switching to the images tab). The copy keeps the search chip alive afterwards.
    async function copyBlobObjectUrl(url: string): Promise<string | undefined> {
        try {
            const response = await fetch(url);
            if (!response.ok) return undefined;
            return URL.createObjectURL(await response.blob());
        } catch {
            return undefined;
        }
    }

    async function handleGridImageSearchDrop(event: Event) {
        const { url, fileName, annotationSampleId, annotationCollectionId } = (
            event as CustomEvent<GridItemDragData>
        ).detail;
        try {
            if (annotationSampleId) {
                // Copy the crop preview up front, while the source URL is still guaranteed valid
                // (before the awaited embedding request gives the source tile a chance to unmount).
                const ownedPreviewUrl = await copyBlobObjectUrl(url);
                try {
                    const { data: storedEmbedding } = await readAnnotationEmbedding({
                        path: {
                            collection_id: annotationCollectionId ?? collectionId,
                            sample_id: annotationSampleId
                        },
                        throwOnError: true
                    });
                    search.setEmbedding({
                        queryText: fileName,
                        embedding: storedEmbedding,
                        imagePreview: ownedPreviewUrl
                            ? { name: fileName, previewUrl: ownedPreviewUrl }
                            : undefined
                    });
                } catch (err) {
                    // The copied preview never reached the search, so revoke it here to avoid a leak.
                    if (ownedPreviewUrl) URL.revokeObjectURL(ownedPreviewUrl);
                    throw err;
                }
                return;
            }

            const response = await fetch(url);
            if (!response.ok) {
                throw new Error(`Failed to fetch dragged image: ${response.statusText}`);
            }
            const blob = await response.blob();
            await search.setImage(new File([blob], fileName, { type: blob.type || 'image/jpeg' }));
        } catch (err: unknown) {
            const message =
                err instanceof Error ? err.message : 'Failed to load dragged image for search';
            search.onError(message);
        }
    }

    afterNavigate(() => {
        trackEvent('collection_opened', {
            dataset_id: collection.dataset_id,
            collection_id: collection.collection_id,
            collection_type: `${collection.sample_type}s`,
            sample_count: collection.total_sample_count
        });
    });

    // Setup event handlers for keyboard shortcuts
    onMount(() => {
        void featureFlagsReady.then(() => {
            featuresLoaded = true;
        });
        if (browser) {
            window.addEventListener('keydown', handleKeyEvent);
            window.addEventListener('keyup', handleKeyEvent);
            window.addEventListener('keydown', handleSelectAllKeydown);
            window.addEventListener(GRID_IMAGE_SEARCH_DROP_EVENT, handleGridImageSearchDrop);
        }
    });

    onDestroy(() => {
        if (browser) {
            window.removeEventListener('keydown', handleKeyEvent);
            window.removeEventListener('keyup', handleKeyEvent);
            window.removeEventListener('keydown', handleSelectAllKeydown);
            window.removeEventListener(GRID_IMAGE_SEARCH_DROP_EVENT, handleGridImageSearchDrop);
            shutdownMaskRendererPool();
        }
    });
    $effect(() => {
        const nextGridType = gridTypeOfRoute(page.route.id);
        if (!nextGridType) {
            return;
        }

        if (lastCollectionId && lastCollectionId !== collectionId) {
            clearSelectedSamples(lastCollectionId);
            clearSelectedSampleAnnotationCrops(lastCollectionId);
            clearPlotSelections(lastCollectionId);
        }

        gridType = nextGridType;
        lastCollectionId = collectionId;

        // Temporary hack to remember where the user was when navigating
        // TODO: also remember state of tags, labels, metadata filters etc. Possible store it in pagestate
        setLastGridType(gridType);
    });

    const hasEmbeddingsQuery = useHasEmbeddings(() => ({ collectionId }));
    const hasEmbeddings = $derived(!!hasEmbeddingsQuery.data);
    const hasMediaWithEmbeddings = $derived(
        (isImages || isVideos || isAnnotations || isPointClouds) && hasEmbeddings
    );
    const collectionSearchPlaceholder = $derived(
        isAnnotations
            ? 'Search annotations by description or image'
            : 'Search samples by description or image'
    );

    const {
        metadataValues,
        metadataInfo,
        categoricalMetadataValues,
        updateCategoricalMetadataValues
    } = useMetadataFilters(() => metadataCollectionId);
    const categoricalMetadataKeys = $derived(selectCategoricalMetadataKeys($metadataInfo));
    const { dimensionsValues } = useDimensions(collectionIdStore);

    const annotationLabelsQuery = useAnnotationLabels(() => ({
        collectionId: collectionId ?? ''
    }));
    const annotationLabelsData = $derived(annotationLabelsQuery?.data);
    // The route param is the root collection ID; classes point to the dataset table.
    $effect(() => setAnnotationClasses(collection.dataset_id, annotationLabelsData ?? []));
    $effect(() => setAnnotationSourceDataset(collection.dataset_id));
    const annotationLabelsStore = toStore(() => annotationLabelsData);

    // Initialize annotation filter hook (must be before annotationCounts to avoid init-order crash)
    const {
        annotationFilter: annotationFilterStore,
        annotationFilterRows,
        selectedAnnotationFilterNames,
        toggleAnnotationFilterSelection,
        setAnnotationFilterSelection,
        setAnnotationCounts,
        setUnannotatedSampleCount,
        includeUnannotatedSamples,
        pruneInvalidSelections
    } = useAnnotationsFilter({
        annotationLabels: annotationLabelsStore
    });

    const metadataFilters = $derived(
        metadataValues
            ? createMetadataFilters($metadataValues, $categoricalMetadataValues)
            : undefined
    );
    const { videoFramesBoundsValues } = useVideoFramesBounds();
    const { videoBoundsValues } = useVideoBounds();

    const {
        imageFilter: imageFilterFromHook,
        filterParams: imageFilterParams,
        imageSortBy,
        imageQueryExpression,
        updateQueryExpr: updateImageQueryExpr,
        updatePlotSelection: updateImagePlotSelection
    } = useImageFilters();

    const {
        videoFilter: videoFilterFromHook,
        filterParams: videoFilterParams,
        videoQueryExpression,
        videoSortBy,
        updateQueryExpr: updateVideoQueryExpr,
        updatePlotSelection: updateVideoPlotSelection
    } = useVideoFilters();

    // The grids keep a plot selection while the filter holds their collection, so a selection
    // left here would come back without its chip. The filter can already hold the entered
    // collection, whose selection must stay.
    function clearPlotSelections(leftCollectionId: string) {
        clearAnnotationPlotSelection(leftCollectionId);
        if (get(imageFilterParams).collection_id === leftCollectionId) {
            updateImagePlotSelection(EMPTY_PLOT_SELECTION);
        }
        if (get(videoFilterParams)?.collection_id === leftCollectionId) {
            updateVideoPlotSelection(EMPTY_PLOT_SELECTION);
        }
    }

    const queryExpression = $derived.by(() => {
        const params = isVideos ? $videoFilterParams : $imageFilterParams;
        if (params?.collection_id !== collectionId) return null;
        return isVideos ? $videoQueryExpression : $imageQueryExpression;
    });
    const updateQueryExpr = $derived(isVideos ? updateVideoQueryExpr : updateImageQueryExpr);

    // Fill the annotation source filter for whatever collection is on screen. Every grid draws
    // its boxes against this one selection, so seeding only from the images-grid menu left the
    // other tabs filtering against another tab's sources.
    useSeedAnnotationSourceFilter(() => collectionId);

    const { scopeToCollection: scopeUnannotatedSamplesFilter } = useUnannotatedSamplesFilter();
    $effect.pre(() => scopeUnannotatedSamplesFilter(collectionId));

    // Selected annotation sources (annotation collections). When a subset is
    // selected the distribution counts only annotations from those sources; the
    // backend restricts the counted annotations by their own collection id.
    const { selectedCollectionIds: selectedAnnotationSourceIds, allSourcesHidden } =
        useAnnotationCollectionsFilter();
    // Only the image and video grids show the "No annotations" row.
    const showsNoAnnotationsRow = $derived(isImages || isVideos);
    const annotationFilterWithUnannotated = $derived<AnnotationsFilter | undefined>(
        showsNoAnnotationsRow && $includeUnannotatedSamples
            ? {
                  ...($annotationFilterStore ?? { filter_type: 'annotations' }),
                  include_unannotated_samples: true
              }
            : $annotationFilterStore
    );
    const annotationFilterForCounts = $derived.by<AnnotationsFilter | undefined>(() => {
        const base = annotationFilterWithUnannotated;
        const sourceIds =
            isAnnotations || isAnnotationDetails ? [collectionId] : $selectedAnnotationSourceIds;
        // An empty list cannot be sent: the backend skips collection_ids when it is falsy, so
        // it would read as "every source". The unchecked-everything case is handled on the
        // results instead, via allSourcesHidden below.
        if (sourceIds.length === 0) return base;
        return {
            ...(base ?? { filter_type: 'annotations' }),
            collection_ids: sourceIds
        };
    });

    // Image-count filter shared by the mix and per-type distribution queries so the counts
    // track the active filters: the plot selection (sample ids, embedding region), tags, query,
    // confusion cell, dimensions, labels, metadata and annotation sources.
    const imageAnnotationCountsFilter = $derived(
        buildImageAnnotationCountsFilter({
            imageFilter: $imageFilterFromHook,
            isAnnotations,
            dimensionsValues: $dimensionsValues,
            annotationFilter: annotationFilterForCounts,
            metadataFilters
        })
    );

    const categoricalCountsFilter = $derived.by((): MetadataValueCountsFilter | undefined => {
        if (isImages && $imageFilterFromHook) {
            return { ...$imageFilterFromHook, filter_type: 'image' };
        }
        if (isVideos && $videoFilterFromHook) {
            return { ...$videoFilterFromHook, filter_type: 'video' };
        }
        return undefined;
    });

    // Annotations of video frames are counted against the frame collection, which
    // is the parent of the annotation collection the route points at.
    const isVideoFrameAnnotations = $derived(
        isAnnotations && parentCollection?.sampleType == SampleType.VIDEO_FRAME
    );

    // The count queries skip the request while every annotation source is unchecked:
    // their results are replaced with an empty list (see annotationCountsData).
    const imageAnnotationCountsQuery = useImageAnnotationCounts(() => ({
        collectionId: datasetId,
        filter: imageAnnotationCountsFilter,
        enabled:
            !isVideos &&
            !isVideoFrames &&
            !isVideoFrameAnnotations &&
            !isPointClouds &&
            !$allSourcesHidden
    }));

    const videoAnnotationCountsFilter = $derived(
        buildVideoAnnotationCountsFilter({
            videoFilter: $videoFilterFromHook,
            metadataFilters,
            annotationFilter: annotationFilterWithUnannotated,
            videoBoundsValues: $videoBoundsValues
        })
    );
    const videoAnnotationCountsQuery = useVideoAnnotationCounts(() => ({
        collectionId,
        filter: videoAnnotationCountsFilter,
        enabled: isVideos && !$allSourcesHidden
    }));

    const unannotatedSampleCountQuery = useUnannotatedSampleCount(() => ({
        ...(isVideos
            ? { sampleType: 'video' as const, collectionId, filter: videoAnnotationCountsFilter }
            : {
                  sampleType: 'image' as const,
                  collectionId: datasetId,
                  filter: imageAnnotationCountsFilter
              }),
        enabled: showsNoAnnotationsRow && !$allSourcesHidden
    }));
    $effect(() =>
        setUnannotatedSampleCount(
            showsNoAnnotationsRow ? unannotatedSampleCountQuery.data : undefined
        )
    );
    const { filterParams: mcapSequenceFilterParams, mcapSequenceFilter } = useMcapSequenceFilters();
    // The grid page sets the filter collection after this layout reads a new route. Until then
    // the filter still belongs to the previous collection.
    const isMcapSequenceFilterOfCollection = $derived(
        $mcapSequenceFilterParams?.collection_id === collectionId
    );
    const mcapSequenceAnnotationCountsQuery = useMcapSequenceAnnotationCounts(() => ({
        collectionId,
        filter: $mcapSequenceFilter,
        enabled: isPointClouds && isMcapSequenceFilterOfCollection && !$allSourcesHidden
    }));

    const videoFrameCountsCollectionId = $derived(
        isVideoFrameAnnotations ? (parentCollection?.collectionId ?? collectionId) : collectionId
    );

    const videoFrameAnnotationCountsQuery = useVideoFrameAnnotationCounts(() => ({
        collectionId: videoFrameCountsCollectionId,
        filter: buildVideoFrameAnnotationCountsFilter({
            metadataFilters,
            annotationFilter: $annotationFilterStore,
            videoFramesBoundsValues: $videoFramesBoundsValues
        }),
        enabled: (isVideoFrames || isVideoFrameAnnotations) && !$allSourcesHidden
    }));

    const annotationCounts = $derived.by(() => {
        if (isVideoFrames || isVideoFrameAnnotations) {
            return videoFrameAnnotationCountsQuery;
        }
        if (isVideos) {
            return videoAnnotationCountsQuery;
        }
        if (isPointClouds) {
            return mcapSequenceAnnotationCountsQuery;
        }
        return imageAnnotationCountsQuery;
    });

    // With every known source unchecked nothing is drawn, so nothing is counted either.
    // The request itself cannot say that, so the empty result is produced here.
    const annotationCountsData = $derived($allSourcesHidden ? [] : annotationCounts.data);

    // Feed annotation counts back into the hook for UI-ready filter rows.
    // Only update when data is present to avoid flicker during query refetch.
    $effect(() => {
        const countsData = annotationCountsData;
        if (countsData) {
            setAnnotationCounts(
                countsData as { label_name: string; total_count: number; current_count?: number }[]
            );
            // Drop selected label filters whose label is absent from the fresh,
            // source-scoped counts (e.g. after switching to a source that doesn't
            // contain the label) so the active filter never points at a hidden label.
            // Cached rows can be stale while their refetch runs. Pruning on them would
            // move the query to another key and abort that refetch, so wait for it.
            if (!annotationCounts.isFetching) {
                pruneInvalidSelections();
            }
        }
    });

    const totalAnnotations = $derived.by(() => {
        const countsData = annotationCountsData;
        if (!countsData) return 0;
        return countsData.reduce(
            (sum: number, item: { [key: string]: string | number }) =>
                sum + Number(item.total_count),
            0
        );
    });

    const isCollectionGrid = $derived(
        isImages || isAnnotations || isVideos || isVideoFrames || isGroups || isPointClouds
    );
    const hasFilterPanel = $derived(isCollectionGrid || isCaptions);

    const panelIsVisible = $derived(
        isPanelVisible($activePanel, {
            isImages,
            hasMediaWithEmbeddings,
            supportsDistribution,
            supportsSampling,
            supportsQuery
        })
    );

    // False only once annotation labels have loaded and come back empty — not
    // while loading, and not just because current filters hide every class.
    const hasAnnotationClasses = $derived(
        annotationLabelsData === undefined || annotationLabelsData.length > 0
    );

    // Clicking a class bar toggles the same annotation-label filter as the
    // sidebar's LabelsMenu, so the plot and sidebar stay in sync.
    const handleClassBarClick = (item: CategoryCount) => {
        toggleAnnotationFilterSelection(item.label, collectionId);
    };

    const distributionPanelVisible = $derived(
        $activePanel === 'distribution' && supportsDistribution
    );

    // The distribution settings live here, so they stay when the panel closes and opens again,
    // and when a sample opens and the grid comes back.
    let distributionCountMode = $state<AnnotationCountMode>(AnnotationCountMode.OBJECTS);
    let distributionSampleTagIds = $state<string[]>([]);
    let histogramBinCount = $state(20);
    let distributionSourceId = $state<string | undefined>(undefined);
    let distributionGroupId = $state<string | undefined>(undefined);

    const handleCategoricalValueToggle = (metadataKey: string, value: string | boolean | null) => {
        const selected = $categoricalMetadataValues[metadataKey] ?? [];
        const exists = selected.some((candidate) => Object.is(candidate, value));
        const next = exists
            ? selected.filter((candidate) => !Object.is(candidate, value))
            : [...selected, value];
        updateCategoricalMetadataValues({
            ...$categoricalMetadataValues,
            [metadataKey]: next
        });
        trackEvent('metadata_filter_changed', {
            collection_id: collectionId,
            field_name: metadataKey,
            action: exists ? 'value_disabled' : 'value_enabled'
        });
    };

    const setCategoricalValues = (metadataKey: string, values: CategoricalMetadataValue[]) => {
        updateCategoricalMetadataValues({ ...$categoricalMetadataValues, [metadataKey]: values });
        trackEvent('metadata_filter_changed', {
            collection_id: collectionId,
            field_name: metadataKey,
            action: 'values_set',
            value_count: values.length
        });
    };

    const clearCategoricalValues = (metadataKey: string) => {
        const next = { ...$categoricalMetadataValues };
        delete next[metadataKey];
        updateCategoricalMetadataValues(next);
        trackEvent('metadata_filter_changed', {
            collection_id: collectionId,
            field_name: metadataKey,
            action: 'values_cleared'
        });
    };

    function handleCombinedMetadataFilterChanged(fieldName: string, min: number, max: number) {
        trackEvent('metadata_filter_changed', {
            collection_id: collectionId,
            field_name: fieldName,
            action: 'range_changed',
            min,
            max
        });
    }
</script>

<div class="flex-none">
    {#if !breadcrumbReplacesTopMenu}
        <Header
            {collection}
            showTour={onboardingEnabled}
            onShowTour={() => useOnboarding().requestReplay()}
        />
    {/if}
    <MenuDialogHost {isImages} {isVideos} {isPointClouds} {hasEmbeddings} {collection} />
</div>

<div class="relative flex min-h-0 flex-1 flex-col">
    <Onboarding
        enabled={onboardingEnabled}
        {isImages}
        {isSampleDetails}
        {collectionId}
        collectionType={page.params.collection_type!}
        {datasetId}
        sampleCount={collection.total_sample_count}
    />
    {#if isSampleDetails || isAnnotationDetails || isGroupDetails || isVideoDetails || isFrameDetails || isPointCloudLabeling || isEvaluationCompare}
        {@render children()}
    {:else}
        <div class="flex min-h-0 flex-1 gap-panel px-panel" data-testid="workspace-body">
            {#if hasFilterPanel}
                <!--
                    Keep the panel mounted while collapsed (only visually hidden). Its children
                    run mount-time $effects that must still fire after a reload with the panel
                    collapsed.
                -->
                <div
                    class="h-full min-h-0 w-80 flex-col {$filterPanelCollapsed ? 'hidden' : 'flex'}"
                    data-testid="filter-panel-body"
                    data-onboarding-filter-panel
                    aria-hidden={$filterPanelCollapsed}
                >
                    <div class="flex min-h-0 flex-1 flex-col rounded-panel bg-card py-4">
                        <PanelTitleBar title="Filters" class="px-4 pb-2">
                            {#snippet leading()}
                                <Filter class="size-5" />
                            {/snippet}
                            {#snippet actions()}
                                <ClearAllFiltersButton
                                    collectionId={metadataCollectionId}
                                    {isCaptions}
                                    {isImages}
                                    {isVideos}
                                    {isVideoFrames}
                                    isMcapSequences={isPointClouds}
                                />
                                <Tooltip content="Hide filters" position="bottom" class="w-max">
                                    <Button
                                        variant="ghost"
                                        icon={PanelLeftClose}
                                        ariaLabel="Hide filters"
                                        buttonProps={{
                                            onclick: toggleFilterPanelCollapsed,
                                            'aria-expanded': true,
                                            'data-testid': 'filter-panel-collapse',
                                            class: 'size-6 p-0'
                                        }}
                                    />
                                </Tooltip>
                            {/snippet}
                        </PanelTitleBar>
                        <div
                            class="mt-2 min-h-0 flex-1 space-y-2 overflow-y-auto px-4 pb-2 [scrollbar-gutter:stable] dark:[color-scheme:dark]"
                        >
                            {#if supportsQuery}
                                {#key collectionId}
                                    <QueryControl
                                        {queryExpression}
                                        {updateQueryExpr}
                                        onOpen={() => {
                                            setActivePanel(
                                                $activePanel === 'queryEditor'
                                                    ? 'none'
                                                    : 'queryEditor'
                                            );
                                        }}
                                    />
                                {/key}
                            {/if}

                            <div>
                                <TagsMenu
                                    collection_id={metadataCollectionId}
                                    {gridType}
                                    {supportsSampling}
                                    allowAssign={!isCaptions}
                                />
                            </div>
                            {#if isImages || isPointClouds}
                                <NamedFiltersSlot {collectionId} isMcapSequences={isPointClouds} />
                            {/if}

                            <EmbeddingSelectionFilterItem
                                {collectionIdStore}
                                {isVideos}
                                {isImages}
                                {isAnnotations}
                                isSequences={isPointClouds}
                            />
                            {#if isImages}
                                <ConfusionCellFilterItem />
                            {/if}
                            {#if isImages}
                                <AnnotationCollectionsMenu {collectionId} />
                            {/if}
                            <!-- Captions support only the tag filter. -->
                            {#if !isCaptions}
                                <LabelsMenu
                                    {annotationFilterRows}
                                    onToggleAnnotationFilter={(label) =>
                                        toggleAnnotationFilterSelection(label, collectionId)}
                                    onSelectionChange={(labels) =>
                                        setAnnotationFilterSelection(labels, collectionId)}
                                    showVisibilityToggle={showAnnotationVisibilityToggle}
                                />
                            {/if}

                            {#if isImages || isVideos || isVideoFrames || isCaptions}
                                {#key collectionId}
                                    <CombinedMetadataDimensionsFilters
                                        collectionId={metadataCollectionId}
                                        showDimensions={!isCaptions}
                                        {isVideos}
                                        {isVideoFrames}
                                        {categoricalCountsFilter}
                                        categoricalKeys={categoricalMetadataKeys}
                                        onCategoricalValueToggle={handleCategoricalValueToggle}
                                        onCategoricalValuesSet={setCategoricalValues}
                                        onCategoricalValuesClear={clearCategoricalValues}
                                        onFilterChanged={handleCombinedMetadataFilterChanged}
                                    />
                                {/key}
                            {/if}
                        </div>
                    </div>
                </div>
            {/if}

            {#snippet mainContent()}
                {#if isCollectionGrid}
                    <div class="flex min-w-0 items-center gap-x-4">
                        {#if hasFilterPanel && $filterPanelCollapsed}
                            <ShowFiltersButton />
                        {/if}
                        <div class="min-w-0 flex-1">
                            <DatasetGridHeader
                                {collectionId}
                                {canSelectAll}
                                isSelectionActive={$selectedCount > 0}
                                {isImages}
                                {isVideos}
                                {isAnnotations}
                                isMcapSequences={isPointClouds}
                                {hasMediaWithEmbeddings}
                                collectionDatasetId={collection.dataset_id}
                                onSelectAll={handleSelectAll}
                                onDeselectAll={clearSelection}
                                searchImage={$searchImage}
                                searchPending={$searchPending}
                                searchPlaceholder={collectionSearchPlaceholder}
                                initialQueryText={$textEmbedding?.queryText ?? ''}
                                onSubmitText={search.setText}
                                onSubmitFile={search.setImage}
                                onSearchClear={search.clear}
                                onSearchError={search.onError}
                            />
                        </div>
                    </div>
                    <Separator class="mb-4 !mt-2 bg-border-hard" />
                {/if}

                <div class="flex min-h-0 min-w-0 flex-1 overflow-hidden">
                    {@render children()}
                </div>
                {#if isCollectionGrid}
                    <SelectionPill selectedCount={$selectedCount} onClear={clearSelection} />
                {/if}
            {/snippet}

            {#snippet paneResizer()}
                <PaneResizer
                    class="relative flex w-panel cursor-col-resize items-center justify-center"
                >
                    <div class="bg-brand z-10 flex h-7 min-w-5 items-center justify-center">
                        <GripVertical class="size-4 text-diffuse-foreground/60" />
                    </div>
                </PaneResizer>
            {/snippet}

            {#if panelIsVisible}
                <div data-testid="pane-group-layout" class="contents">
                    <PaneGroup direction="horizontal" class="min-w-0 flex-1">
                        <Pane defaultSize={65} minSize={35} class="flex">
                            <div
                                class="relative flex min-w-0 flex-1 flex-col space-y-4 rounded-panel bg-card p-4 pb-2"
                            >
                                {@render mainContent()}
                            </div>
                        </Pane>

                        {@render paneResizer()}

                        <Pane defaultSize={35} minSize={25} class="flex min-h-0 flex-col">
                            {#if $activePanel === 'sampling' && supportsSampling}
                                {#await import('#lib/components/Sampling/StudioSamplingWizard/StudioSamplingWizard.svelte') then { default: StudioSamplingWizard }}
                                    {#key collectionId}
                                        <StudioSamplingWizard
                                            {collectionId}
                                            viewParams={isVideos
                                                ? {
                                                      mode: 'video',
                                                      collection_id:
                                                          $videoFilterParams?.collection_id ?? '',
                                                      filter: $videoFilterFromHook ?? {},
                                                      text_embedding: $textEmbedding?.embedding,
                                                      sort_by: $textEmbedding
                                                          ? undefined
                                                          : ($videoSortBy ?? undefined)
                                                  }
                                                : {
                                                      ...$imageFilterParams,
                                                      query_expr: $imageQueryExpression?.query_expr,
                                                      sort_by: $textEmbedding
                                                          ? undefined
                                                          : ($imageSortBy ?? undefined)
                                                  }}
                                            onClose={() => setActivePanel('none')}
                                        />
                                    {/key}
                                {/await}
                            {:else if $activePanel === 'evaluationRuns' && supportsEvaluation}
                                {#await import('#lib/components/EvaluationRunsPanel/EvaluationRunsPanel.svelte') then { default: EvaluationRunsPanel }}
                                    <EvaluationRunsPanel
                                        onClose={() => setActivePanel('none')}
                                        {evaluationRuns}
                                        isLoading={evaluationRunsQuery.isLoading}
                                        error={evaluationRunsQuery.error?.message}
                                        datasetId={collection.dataset_id}
                                        {collectionId}
                                        onCompare={(runIds) =>
                                            goto(
                                                routeHelpers.toEvaluationCompare(
                                                    page.params.dataset_id!,
                                                    page.params.collection_type!,
                                                    collectionId,
                                                    runIds
                                                )
                                            )}
                                    />
                                {/await}
                            {:else if $activePanel === 'embeddingPlot' && hasMediaWithEmbeddings}
                                {#await import('#lib/components/PlotPanel/PlotPanel.svelte') then { default: PlotPanel }}
                                    <!-- PlotPanel captures collectionId at mount; remount it when
                                     switching collections (e.g. images <-> annotations tab). -->
                                    {#key collectionId}
                                        <PlotPanel {collectionId} />
                                    {/key}
                                {/await}
                            {:else if $activePanel === 'queryEditor' && supportsQuery}
                                {#await import('#lib/components/QueryEditorPanel/QueryEditorPanel.svelte') then { default: QueryEditorPanel }}
                                    {#key collectionId}
                                        <QueryEditorPanel
                                            {collectionId}
                                            sampleType={isVideos ? 'video' : 'image'}
                                            {queryExpression}
                                            {updateQueryExpr}
                                            onClose={() => setActivePanel('none')}
                                        />
                                    {/key}
                                {/await}
                            {:else if distributionPanelVisible && isVideos}
                                {#await import('./VideoDistributionPanel/VideoDistributionPanel.svelte') then { default: VideoDistributionPanel }}
                                    {#key collectionId}
                                        <VideoDistributionPanel
                                            {collectionId}
                                            {hasAnnotationClasses}
                                            selectedClassNames={$selectedAnnotationFilterNames}
                                            onClassBarClick={handleClassBarClick}
                                            onClose={() => setActivePanel('none')}
                                            bind:histogramBinCount
                                            bind:selectedSourceId={distributionSourceId}
                                            bind:selectedGroupId={distributionGroupId}
                                        />
                                    {/key}
                                {/await}
                            {:else if distributionPanelVisible}
                                {#await import('./ImageDistributionPanel/ImageDistributionPanel.svelte') then { default: ImageDistributionPanel }}
                                    {#key collectionId}
                                        <ImageDistributionPanel
                                            {collectionId}
                                            {datasetId}
                                            filter={imageAnnotationCountsFilter}
                                            annotationCounts={annotationCounts.data}
                                            {hasAnnotationClasses}
                                            selectedClassNames={$selectedAnnotationFilterNames}
                                            onClassBarClick={handleClassBarClick}
                                            onClose={() => setActivePanel('none')}
                                            bind:countMode={distributionCountMode}
                                            bind:histogramBinCount
                                            bind:comparisonTagIds={distributionSampleTagIds}
                                            bind:selectedSourceId={distributionSourceId}
                                            bind:selectedGroupId={distributionGroupId}
                                        />
                                    {/key}
                                {/await}
                            {/if}
                        </Pane>
                    </PaneGroup>
                </div>
            {:else}
                <!-- Normal layout (no side panel) -->
                <div
                    class="relative flex min-w-0 flex-1 flex-col space-y-4 rounded-panel bg-card p-4 pb-2"
                >
                    {@render mainContent()}
                </div>
            {/if}
            {#if isCollectionGrid && (supportsDistribution || hasMediaWithEmbeddings)}
                <div data-testid="side-panel-tabs" class="contents">
                    <SidePanelTabs
                        {collectionId}
                        {supportsQuery}
                        {hasMediaWithEmbeddings}
                        {supportsEvaluation}
                        {supportsSampling}
                        {supportsDistribution}
                    />
                </div>
            {/if}
            {#if hasEmbeddings && $isCreateClassifiersPanelOpen}
                {#await import('#lib/components/FewShotClassifier/CreateClassifierDialog.svelte') then { default: CreateClassifierDialog }}
                    <CreateClassifierDialog />
                {/await}
            {/if}
            {#if hasEmbeddings && $isRefineClassifiersPanelOpen}
                {#await import('#lib/components/FewShotClassifier/RefineClassifierDialog.svelte') then { default: RefineClassifierDialog }}
                    <RefineClassifierDialog />
                {/await}
            {/if}
        </div>
        <Footer
            totalSamples={collection?.total_sample_count}
            filteredSamples={isCaptions ? $filteredCaptionCount : $filteredSampleCount}
            {totalAnnotations}
            filteredAnnotations={$filteredAnnotationCount}
        />
    {/if}
</div>
