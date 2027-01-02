<script lang="ts">
    import { GroupsGrid } from '#lib/components/GroupsGrid/index.ts';
    import { useGroupsInfinite } from '#lib/hooks/useGroupsInfinite/index.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import { page } from '$app/state';
    import { routeHelpers } from '#lib/routes.ts';
    import { goto } from '$app/navigation';
    import type { GroupView } from '#lib/api/lightly_studio_local/index.ts';
    import { isImageView, isVideoView } from '#lib/utils/index.ts';

    const collectionId = $derived(page.params.collection_id!);
    const collectionType = $derived(page.params.collection_type!);
    const datasetId = $derived(page.params.dataset_id!);

    const { data, query, loadMore, totalCount } = useGroupsInfinite(() => collectionId);
    const { setfilteredSampleCount } = useGlobalStorage();

    $effect(() => {
        setfilteredSampleCount($totalCount);
    });

    const groups = $derived($data);
    const isLoading = $derived(query.isPending && groups.length === 0);
    const isEmpty = $derived(query.isSuccess && groups.length === 0);
    const hasNextPage = $derived(query.hasNextPage ?? false);
    const isFetchingNextPage = $derived(query.isFetchingNextPage);

    const navigateToSampleDetailsByView = (view: GroupView) => {
        if (isVideoView(view.group_preview)) {
            goto(
                routeHelpers.toVideosDetails({
                    datasetId,
                    collectionType,
                    collectionId,
                    sampleId: view.group_preview.sample_id,
                    groupId: view.sample_id
                })
            );
        } else if (isImageView(view.group_preview)) {
            goto(
                routeHelpers.toSample({
                    datasetId,
                    collectionType,
                    collectionId,
                    sampleId: view.group_preview.sample_id,
                    groupId: view.sample_id
                })
            );
        }
    };
</script>

<GroupsGrid
    {groups}
    {isLoading}
    {isEmpty}
    {hasNextPage}
    {isFetchingNextPage}
    {navigateToSampleDetailsByView}
    onLoadMore={loadMore}
/>
