<script lang="ts">
    import {
        AnnotationOrderBy,
        CollectionSearch,
        GridHeader,
        ImageOrderBy,
        VideoOrderBy
    } from '$lib/components';
    import GridHeaderSelectAllButton from '$lib/components/GridHeaderSelectAllButton/GridHeaderSelectAllButton.svelte';
    import TileFieldsMenu from '$lib/components/TileFieldsMenu/TileFieldsMenu.svelte';
    import {
        getAnnotationTileFieldOptions,
        getTileFieldOptions
    } from '$lib/components/TileFieldsMenu/getTileFieldOptions';
    import { useAnnotationCollectionsFilter } from '$lib/hooks/useAnnotationCollectionsFilter/useAnnotationCollectionsFilter';
    import { useMetadataFilters } from '$lib/hooks/useMetadataFilters/useMetadataFilters';
    import { useTags } from '$lib/hooks/useTags/useTags';
    import { useTileFieldsEnabled } from '$lib/hooks/useTileFields/useTileFields';

    type SearchImage = { name: string; previewUrl: string };

    interface Props {
        collectionId: string;
        canSelectAll: boolean;
        isSelectionActive: boolean;
        isImages: boolean;
        isVideos: boolean;
        isAnnotations: boolean;
        hasMediaWithEmbeddings: boolean;
        collectionDatasetId: string;
        onSelectAll: () => Promise<void>;
        onDeselectAll: () => void;
        searchImage: SearchImage | undefined;
        searchPending: boolean;
        searchPlaceholder?: string;
        initialQueryText: string;
        onSubmitText: (text: string) => void;
        onSubmitFile: (file: File) => void | Promise<void>;
        onSearchClear: () => void;
        onSearchError: (message: string) => void;
    }

    const {
        collectionId,
        canSelectAll,
        isSelectionActive,
        isImages,
        isVideos,
        isAnnotations,
        hasMediaWithEmbeddings,
        onSelectAll,
        onDeselectAll,
        searchImage,
        searchPending,
        searchPlaceholder,
        initialQueryText,
        onSubmitText,
        onSubmitFile,
        onSearchClear,
        onSearchError,
        collectionDatasetId
    }: Props = $props();

    const tileFieldsEnabled = useTileFieldsEnabled();
    // The collection layout loads the metadata info of the collection on screen.
    const { metadataInfo } = useMetadataFilters();
    // The tag filter loads the tags of the collection on screen.
    const { tags } = $derived(useTags({ collection_id: collectionId, autoLoad: false }));
    const { collectionIdToName } = useAnnotationCollectionsFilter();
    const tileFieldGroups = $derived(
        isAnnotations
            ? getAnnotationTileFieldOptions()
            : getTileFieldOptions({
                  tags: $tags,
                  sources: Object.entries($collectionIdToName).map(([id, name]) => ({ id, name })),
                  metadataKeys: ($metadataInfo ?? []).map((info) => info.name)
              })
    );
</script>

<GridHeader>
    {#snippet selectionControls(compact)}
        {#if canSelectAll}
            <GridHeaderSelectAllButton
                checked={isSelectionActive}
                {onSelectAll}
                {onDeselectAll}
                {compact}
            />
        {/if}
    {/snippet}
    {#snippet auxControls(compact)}
        {#if (isImages || isAnnotations) && $tileFieldsEnabled}
            <TileFieldsMenu {collectionId} groups={tileFieldGroups} {compact} />
        {/if}
        {#if isImages}
            <ImageOrderBy {collectionId} datasetId={collectionDatasetId} />
        {:else if isVideos}
            <VideoOrderBy {collectionId} />
        {:else if isAnnotations}
            <AnnotationOrderBy {collectionId} datasetId={collectionDatasetId} />
        {/if}
    {/snippet}
    {#if hasMediaWithEmbeddings}
        <div class="relative" role="region" data-grid-search-drop-target data-onboarding-search>
            <CollectionSearch
                image={searchImage}
                isPending={searchPending}
                {searchPlaceholder}
                {initialQueryText}
                {onSubmitText}
                {onSubmitFile}
                onClear={onSearchClear}
                onError={onSearchError}
            />
        </div>
    {/if}
</GridHeader>
