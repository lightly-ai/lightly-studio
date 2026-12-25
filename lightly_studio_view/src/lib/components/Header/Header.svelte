<script lang="ts">
    import { Logo } from '#lib/components/index.ts';
    import { useHasEmbeddings } from '#lib/hooks/useHasEmbeddings/useHasEmbeddings.ts';
    import { page } from '$app/state';
    import NavigationMenu from '../NavigationMenu/NavigationMenu.svelte';
    import { isImagesRoute, isMcapSequencesRoute, isVideosRoute } from '#lib/routes.ts';
    import Menu from '#lib/components/Header/Menu.svelte';
    import type { CollectionView } from '#lib/api/lightly_studio_local/index.ts';
    import { useCollectionWithChildren } from '#lib/hooks/useCollection/useCollection.ts';
    import UserAvatar from '#lib/components/UserAvatar/UserAvatar.svelte';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';
    import {
        EditModeControls,
        useEditModeShortcuts
    } from '#lib/components/EditModeControls/index.ts';

    interface Props {
        collection: CollectionView;
        showTour?: boolean;
        onShowTour?: () => void;
    }

    let { collection, showTour = false, onShowTour }: Props = $props();

    const isImages = $derived(isImagesRoute(page.route.id));
    const isVideos = $derived(isVideosRoute(page.route.id));
    const isPointClouds = $derived(isMcapSequencesRoute(page.route.id));

    const hasEmbeddingsQuery = useHasEmbeddings(() => ({ collectionId: collection.collection_id }));
    const hasEmbeddings = $derived(!!hasEmbeddingsQuery.data);

    const datasetId = $derived(page.params.dataset_id!);
    const { collection: datasetCollection } = useCollectionWithChildren({
        getCollectionId: () => datasetId
    });

    const { handleKeyDown } = useEditModeShortcuts(() => collection.collection_id);

    const { user } = useAuth();
</script>

<svelte:window onkeydown={handleKeyDown} />

<header>
    <div
        class="p mb-panel border-b border-border-hard bg-card px-4 py-3 pl-8 text-diffuse-foreground"
    >
        <div class="flex items-center justify-between">
            <div class="flex w-[320px]">
                {#if datasetCollection.data}
                    {@const dataset = datasetCollection.data}
                    <a
                        href="/datasets/{dataset.collection_id}/{dataset.sample_type.toLowerCase()}/{dataset.collection_id}"
                    >
                        <Logo />
                    </a>
                {:else}
                    <a href="/"><Logo /></a>
                {/if}
            </div>
            <div class="flex flex-1 justify-start">
                {#if datasetCollection.data}
                    <NavigationMenu collection={datasetCollection.data} />
                {/if}
            </div>
            <div class="flex flex-auto justify-end gap-2">
                <Menu
                    {isImages}
                    {isVideos}
                    {isPointClouds}
                    {hasEmbeddings}
                    {collection}
                    {user}
                    {showTour}
                    {onShowTour}
                />
                {#if hasMinimumRole(user?.role, 'labeler')}
                    <EditModeControls
                        collectionId={collection.collection_id}
                        testIdPrefix="header"
                    />
                {/if}
                {#if user}
                    <div data-testid="header-user-avatar">
                        <UserAvatar {user} />
                    </div>
                {/if}
            </div>
        </div>
    </div>
</header>

<style>
    :global {
        @media screen and (min-width: 1101px) {
            .menu-trigger > .lucide-menu {
                display: none;
            }
        }

        @media screen and (max-width: 1100px) {
            .menu-trigger {
                width: 2.5rem;
                justify-content: center;
                padding: 0;
            }

            .nav-button > span {
                display: none;
            }

            .menu-trigger > .lucide-chevron-down {
                display: none;
            }
        }
    }
</style>
