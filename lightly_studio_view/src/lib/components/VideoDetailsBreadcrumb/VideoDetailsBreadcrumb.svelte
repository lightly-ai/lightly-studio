<script lang="ts">
    import type { CollectionView } from '#lib/api/lightly_studio_local/index.ts';
    import { useAdjacentVideos } from '#lib/hooks/useAdjacentVideos/useAdjacentVideos.ts';
    import { routeHelpers } from '#lib/routes.ts';
    import DetailsBreadcrumb from '../DetailsBreadcrumb/DetailsBreadcrumb.svelte';

    const {
        rootCollection,
        collectionType,
        datasetId,
        sampleId
    }: {
        rootCollection: CollectionView;
        collectionType: string;
        datasetId: string;
        sampleId: string;
    } = $props();

    const { query: sampleAdjacentQuery } = $derived(
        useAdjacentVideos({
            sampleId,
            collectionId: rootCollection.collection_id
        })
    );
</script>

<DetailsBreadcrumb
    {rootCollection}
    section="Videos"
    subsection="Video"
    index={sampleAdjacentQuery?.data?.current_sample_position}
    navigateTo={(collectionId) => routeHelpers.toVideos(datasetId, collectionType, collectionId)}
    totalCount={sampleAdjacentQuery?.data?.total_count}
/>
