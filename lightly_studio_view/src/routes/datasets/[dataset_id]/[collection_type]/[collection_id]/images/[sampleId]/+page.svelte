<script lang="ts">
    import { page } from '$app/state';
    import { createSampleDetailsToolbarContext } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
    import { ImageDetails, SampleDetailsPageContainer } from '#lib/components/index.ts';
    import GroupsComponentsMenu from '#lib/components/GroupsComponentsMenu/GroupsComponentsMenu.svelte';
    import LayoutCard from '#lib/components/LayoutCard/LayoutCard.svelte';
    import { useTrackSampleInspected } from '#lib/hooks/index.ts';
    import { isImagesRoute } from '#lib/routes.ts';

    const { children } = $props();

    createSampleDetailsToolbarContext();

    const sampleId = $derived(page.params.sampleId!);
    const datasetId = $derived(page.params.dataset_id!);
    const collectionType = $derived(page.params.collection_type);
    const collection = page.data.collection;
    const collectionId = $derived(page.params.collection_id!);

    useTrackSampleInspected(() => collectionId, 'image', isImagesRoute);

    const groupId = $derived.by(() => {
        return page.url.searchParams.get('group_id') ?? undefined;
    });
</script>

{#if collectionType === 'group' && groupId}
    <div class="flex h-full gap-4 px-4 pb-4">
        <div class="flex-none">
            <LayoutCard className="p-4 max-h-full overflow-y-auto dark:[color-scheme:dark]">
                <GroupsComponentsMenu {groupId} componentId={sampleId} {datasetId} {collectionId} />
            </LayoutCard>
        </div>

        <div class="grow">
            <LayoutCard className="p-4">
                <ImageDetails {sampleId} {collection}>
                    {#if children}
                        {@render children()}
                    {/if}
                </ImageDetails>
            </LayoutCard>
        </div>
    </div>
{:else}
    <SampleDetailsPageContainer data-testid="sample-details" data-onboarding-detail>
        <ImageDetails {sampleId} {collection}>
            {#if children}
                {@render children()}
            {/if}
        </ImageDetails>
    </SampleDetailsPageContainer>
{/if}
