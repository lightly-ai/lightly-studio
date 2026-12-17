<script lang="ts">
    import { getImagePreviewOrder } from '$lib/contexts/ImagePreviewOrder';
    import { useDimensions } from '$lib/hooks/useDimensions/useDimensions';
    import type { DimensionBounds } from '$lib/services/loadDimensionBounds';
    import {
        useAnnotationCollectionsFilter,
        useOnboarding,
        useTileFields,
        useUnannotatedSamplesFilter
    } from '$lib/hooks';
    import { type TextEmbedding, useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import {
        useMetadataFilters,
        createMetadataFilters
    } from '$lib/hooks/useMetadataFilters/useMetadataFilters';
    import { useSettings } from '$lib/hooks/useSettings';
    import { useSelectedAnnotationsFilter } from '$lib/hooks/useAnnotationsFilter/useAnnotationsFilter';
    import { useTags } from '$lib/hooks/useTags/useTags';
    import { useWorkflowGridFilter } from '$lib/hooks/useWorkflowGridFilter/useWorkflowGridFilter.svelte';
    import { useWorkflowStatusFilter } from '$lib/hooks/useWorkflowStatusFilter/useWorkflowStatusFilter';
    import { routeHelpers } from '$lib/routes';
    import { onMount } from 'svelte';
    import type { Readable } from 'svelte/store';
    import {
        useImagesInfinite,
        type ImagesInfiniteParams
    } from '$lib/hooks/useImagesInfinite/useImagesInfinite';
    import { useScrollRestoration } from '$lib/hooks/useScrollRestoration/useScrollRestoration';
    import { useImageFilters } from '$lib/hooks/useImageFilters/useImageFilters';
    import type { ImageView } from '$lib/api/lightly_studio_local';
    import { goto } from '$app/navigation';
    import {
        datasetNavOptions,
        toWorkflowSampleURL
    } from '$lib/components/Workflow/datasetNavigation';
    import { isEqual } from 'lodash-es';
    import { mergeExternalFilters, paramsWithoutExternalFilters } from './syncFilterParams';
    import { clearPlotSelectionForCollection } from '$lib/hooks/useEmbeddingFilter/useEmbeddingPlotSelection';
    import { GridContainer } from '../GridContainer';
    import { Grid } from '../Grid';
    import { GridItem } from '../GridItem';
    import { getGridImageURL, getLoadedPageItems, TILE_FIELD_FILENAME } from '$lib/utils';
    import { selectRangeByAnchor } from '$lib/utils/selectRangeByAnchor';
    import { page } from '$app/state';
    import { SampleGridItemSlot } from '$lib/extensions';
    import SampleImageGridItem from '../SampleImageGridItem/SampleImageGridItem.svelte';
    import { IMAGE_TILE_FIELD_GRID } from '$lib/components/TileFieldsMenu';
    import BulkClassificationPanelContainer from '../BulkClassificationPanel/BulkClassificationPanelContainer.svelte';

    // Import the settings hook
    const { gridViewSampleRenderingStore } = useSettings();

    type ImagesProps = {
        collection_id: string;
        sampleWidth: number;
        textEmbedding: Readable<TextEmbedding | undefined>;
    };
    const { collection_id, textEmbedding }: ImagesProps = $props();

    const { selectedAnnotationFilterIdsArray: selectedAnnotationFilterIds } =
        useSelectedAnnotationsFilter();

    const { tagsSelected } = $derived.by(() =>
        useTags({
            collection_id
        })
    );

    const { dimensionsValues: dimensions } = useDimensions();
    const { includeUnannotatedSamples } = useUnannotatedSamplesFilter();
    const { selectedCollectionIds: selectedAnnotationSourceIds, allSourcesHidden } =
        useAnnotationCollectionsFilter();
    // Without sources, every image is unannotated, so the "No annotations" filter matches all.
    const filtersUnannotatedImages = $derived($includeUnannotatedSamples && !$allSourcesHidden);
    const { metadataValues, categoricalMetadataValues } = $derived.by(() =>
        useMetadataFilters(collection_id)
    );

    const {
        getCollectionVersion,
        setfilteredSampleCount,
        getSelectedSampleIds,
        setRangeSelectionForCollection,
        toggleSampleSelection,
        sampleSize
    } = useGlobalStorage();
    const columnCount = $derived($sampleSize.width);

    const workflowGrid = useWorkflowGridFilter(() => collection_id);
    const { selectedWorkflowStates } = $derived(useWorkflowStatusFilter(collection_id));
    const workflowStates = $derived(workflowGrid.statesToFilter($selectedWorkflowStates));

    const { shownTileFields } = useTileFields();
    const tileFields = $derived(
        $shownTileFields(collection_id, IMAGE_TILE_FIELD_GRID.defaultFieldIds)
    );
    const showFilenames = $derived(tileFields.includes(TILE_FIELD_FILENAME));

    const samplesParams = $derived({
        collection_id,
        mode: 'normal' as const,
        filters: {
            annotation_label_ids: $selectedAnnotationFilterIds?.length
                ? $selectedAnnotationFilterIds
                : undefined,
            include_unannotated_samples: filtersUnannotatedImages || undefined,
            // An image counts as unannotated when the selected sources have no annotation on it.
            collection_ids: filtersUnannotatedImages ? $selectedAnnotationSourceIds : undefined,
            tag_ids: $tagsSelected.size > 0 ? Array.from($tagsSelected) : undefined,
            workflow_states: workflowStates,
            dimensions: $dimensions ?? undefined
        },
        metadata_values: $metadataValues,
        categorical_metadata_values: $categoricalMetadataValues,
        text_embedding: $textEmbedding?.embedding
    });

    const { filterParams, updateFilterParams, imageQueryExpression, imageSortBy } =
        useImageFilters();

    $effect(() => {
        // Synchronize the global filter parameters with the local samples parameters
        const baseParams = samplesParams as ImagesInfiniteParams;
        const currentParams = $filterParams;

        if (currentParams && currentParams.collection_id !== baseParams.collection_id) {
            clearPlotSelectionForCollection(
                currentParams.collection_id,
                setRangeSelectionForCollection
            );
        }

        // Compare parameters excluding the externally-set filters (sample_ids /
        // confusion_cell) to detect if other filters have changed.
        if (
            currentParams &&
            isEqual(
                paramsWithoutExternalFilters(baseParams),
                paramsWithoutExternalFilters(currentParams)
            )
        ) {
            return;
        }

        // Merge the externally-set selection and confusion cell into the new parameters
        // and update the global filter parameters.
        updateFilterParams(mergeExternalFilters(baseParams, currentParams));
    });

    const previewOrder = getImagePreviewOrder();
    const priorityIds = $derived(previewOrder?.idsFor(collection_id));
    const { samples: infiniteSamples } = useImagesInfinite(() => ({
        ...$filterParams,
        priority_sample_ids: priorityIds,
        collection_id: collection_id,
        query_expr: $imageQueryExpression?.query_expr,
        sort_by: $textEmbedding ? undefined : ($imageSortBy ?? undefined)
    }));

    $effect(() => workflowGrid.onGridRefetching(infiniteSamples.isRefetching));

    // Derived list of samples from TanStack infinite query
    const samples: ImageView[] = $derived(
        infiniteSamples && infiniteSamples.data
            ? infiniteSamples.data.pages.flatMap((page: { data?: ImageView[] }) => page.data ?? [])
            : []
    );
    const selectedSampleIds = $derived(getSelectedSampleIds(collection_id));
    let selectionAnchorSampleId = $state<string | null>(null);

    let isReady = $state(false);
    const sampleGridOverscan = 30;

    // Initialize objectFit with default and update when settings are loaded
    let objectFit = $state($gridViewSampleRenderingStore); // Use store value directly

    const { initialize, savePosition, getRestoredPosition } =
        useScrollRestoration('samples_scroll');

    onMount(() => {
        initialize();

        // Called by the onboarding "Open sample" button to navigate to the first
        // visible sample without relying on synthetic DOM event dispatch.
        // Registered synchronously so Svelte can invoke the returned cleanup on unmount.
        function handleOpenFirstSample() {
            const firstSample = samples[0];
            if (firstSample) handleOnDoubleClick(firstSample);
        }
        const cleanupOnboarding =
            useOnboarding().registerOpenFirstSampleHandler(handleOpenFirstSample);

        // Load collection version for caching; guard isReady against stale updates.
        let mounted = true;
        getCollectionVersion(collection_id).then(() => {
            if (mounted) isReady = true;
        });

        return () => {
            mounted = false;
            cleanupOnboarding();
        };
    });

    const confusionCell = $derived(
        $filterParams.mode === 'normal' ? $filterParams.filters?.confusion_cell : undefined
    );

    const filterHash = $derived.by(() => {
        const parts = [
            $selectedAnnotationFilterIds.join(','),
            $imageQueryExpression?.query_expr_str,
            Array.from($tagsSelected).join(','),
            ...dimensionsHashParts($dimensions),
            // Hash the effective metadata filters, not the raw slider values, so
            // /metadata/info seeding full-range values does not change the scroll
            // key and yank the grid to the top.
            JSON.stringify(createMetadataFilters($metadataValues, $categoricalMetadataValues)),
            $textEmbedding?.queryText,
            confusionCell ? JSON.stringify(confusionCell) : '',
            filtersUnannotatedImages ? `unannotated:${$selectedAnnotationSourceIds.join(',')}` : '',
            JSON.stringify($imageSortBy),
            priorityIds ? 'sampling-preview' : ''
        ];

        return parts.filter(Boolean).join('|');
    });

    function dimensionsHashParts(dimensions: DimensionBounds | null) {
        return [
            `${dimensions?.min_width}-${dimensions?.max_width}`,
            `${dimensions?.min_height}-${dimensions?.max_height}`
        ];
    }

    const initialScrollPosition = $derived(priorityIds ? 0 : getRestoredPosition(filterHash));

    function handleScroll(event: Event) {
        const scrollTop = (event.target as HTMLElement).scrollTop;
        savePosition(scrollTop, filterHash);
    }

    // Add reactive effect to update objectFit when settings change
    $effect(() => {
        // Update objectFit whenever the grid view rendering setting changes
        objectFit = $gridViewSampleRenderingStore;
    });

    // Set total count when data is available
    $effect(() => {
        if (infiniteSamples.isSuccess && infiniteSamples.data?.pages.length > 0) {
            setfilteredSampleCount(infiniteSamples.data.pages[0].total_count);
        }
    });

    function handleLoadMore() {
        if (infiniteSamples.hasNextPage && !infiniteSamples.isFetchingNextPage) {
            infiniteSamples.fetchNextPage();
        }
    }

    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type!);

    // A sample in a batch opens in workflow mode. Prev/next follows this grid's order either way.
    function handleOnDoubleClick(sample: ImageView) {
        if (datasetId && collectionType) {
            useOnboarding().dispatchOpeningSample(collection_id);
            goto(
                toWorkflowSampleURL(
                    routeHelpers.toSample({
                        sampleId: sample.sample_id,
                        datasetId,
                        collectionType,
                        collectionId: collection_id
                    }),
                    sample.workflow
                ),
                datasetNavOptions
            );
        }
    }

    function handleSampleSelect({
        sampleId,
        index,
        shiftKey
    }: {
        sampleId: string;
        index: number;
        shiftKey: boolean;
    }) {
        selectionAnchorSampleId = selectRangeByAnchor({
            sampleIdsInOrder: samples.map((sample) => sample.sample_id),
            selectedSampleIds: $selectedSampleIds,
            clickedSampleId: sampleId,
            clickedIndex: index,
            shiftKey,
            anchorSampleId: selectionAnchorSampleId,
            onSelectSample: (selectedSampleId) =>
                toggleSampleSelection(selectedSampleId, collection_id)
        });
    }

    function handleGridItemSelect(
        event: MouseEvent | KeyboardEvent,
        sampleId: string,
        index: number
    ) {
        handleSampleSelect({ sampleId, index, shiftKey: event.shiftKey });
    }

    const scrollResetKey = $derived(filterHash + ($textEmbedding?.queryText ?? ''));
</script>

<div class="flex h-full min-w-0 flex-1">
    <div class="min-w-0 flex-1">
        <GridContainer
            message={{
                loading: 'Loading images...',
                error: 'Error loading images',
                empty: {
                    title: 'No images found',
                    description: "This collection doesn't contain any images."
                }
            }}
            status={{
                loading: infiniteSamples.isPending,
                error: infiniteSamples.isError,
                empty: infiniteSamples.isSuccess && samples.length === 0,
                success: isReady
            }}
            loader={{
                loadMore: handleLoadMore,
                disabled: !infiniteSamples.hasNextPage || infiniteSamples.isFetchingNextPage,
                loading: infiniteSamples.isFetchingNextPage
            }}
            itemCount={samples.length}
        >
            {#snippet children({ footer })}
                <Grid
                    itemCount={samples.length}
                    {columnCount}
                    overScan={sampleGridOverscan}
                    onScroll={handleScroll}
                    {initialScrollPosition}
                    {scrollResetKey}
                    gridProps={{ 'data-testid': 'images-grid', class: 'dark:[color-scheme:dark]' }}
                >
                    {#snippet gridItem({ index, style, width, height })}
                        {#if samples[index]}
                            {#key samples[index].sample_id}
                                {@const displayTextOnImage = showFilenames
                                    ? samples[index].file_name
                                    : samples[index].captions?.[0]?.text}
                                <GridItem
                                    {width}
                                    {height}
                                    {style}
                                    dataSampleName={samples[index].file_name}
                                    dataIndex={index}
                                    dataTestId="sample-grid-item"
                                    isSelected={$selectedSampleIds.has(samples[index].sample_id)}
                                    ariaLabel={`View image: ${samples[index].file_name}`}
                                    dragData={{
                                        url: getGridImageURL({
                                            sampleId: samples[index].sample_id,
                                            quality: 'raw'
                                        }),
                                        fileName: samples[index].file_name
                                    }}
                                    ondblclick={() => handleOnDoubleClick(samples[index])}
                                    onSelect={(event) =>
                                        handleGridItemSelect(
                                            event,
                                            samples[index].sample_id,
                                            index
                                        )}
                                >
                                    <SampleImageGridItem
                                        sample={samples[index]}
                                        {objectFit}
                                        tileWidth={width}
                                        tileHeight={height}
                                        {displayTextOnImage}
                                        {tileFields}
                                    />
                                    <SampleGridItemSlot
                                        sampleId={samples[index].sample_id}
                                        pageSampleIds={getLoadedPageItems(samples, index).map(
                                            (sample) => sample.sample_id
                                        )}
                                        {width}
                                    />
                                </GridItem>
                            {/key}
                        {/if}
                    {/snippet}
                    {#snippet footerItem()}
                        {@render footer()}
                    {/snippet}
                </Grid>
            {/snippet}
        </GridContainer>
    </div>
    <BulkClassificationPanelContainer collectionId={collection_id} />
</div>
