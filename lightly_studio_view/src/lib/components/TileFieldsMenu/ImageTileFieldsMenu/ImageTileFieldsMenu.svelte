<script lang="ts">
    import {
        useAnnotationCollectionsFilter,
        useMetadataFilters,
        useTags
    } from '#lib/hooks/index.ts';
    import { getImageTileFieldGroups, IMAGE_TILE_FIELD_GRID } from '../tileFieldGroups';
    import TileFieldsMenu from '../TileFieldsMenu.svelte';

    interface Props {
        collectionId: string;
        compact: boolean;
    }

    const { collectionId, compact }: Props = $props();

    // The collection layout loads the metadata info of the collection on screen.
    const { metadataInfo } = useMetadataFilters();
    // The tag filter loads the tags of the collection on screen.
    const { tags } = $derived(useTags({ collection_id: collectionId, autoLoad: false }));
    const { collectionIdToName } = useAnnotationCollectionsFilter();
    const groups = $derived(
        getImageTileFieldGroups({
            tags: $tags,
            collectionIdToName: $collectionIdToName,
            metadataKeys: ($metadataInfo ?? []).map((info) => info.name)
        })
    );
</script>

<TileFieldsMenu {collectionId} grid={{ ...IMAGE_TILE_FIELD_GRID, groups }} {compact} />
