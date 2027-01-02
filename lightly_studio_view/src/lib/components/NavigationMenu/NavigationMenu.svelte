<script lang="ts">
    import type { BreadcrumbLevel } from './types';
    import { findNavigationPath, buildBreadcrumbLevels } from './utils';
    import { page } from '$app/state';
    import LayoutDashboard from '@lucide/svelte/icons/layout-dashboard';
    import { type CollectionView } from '#lib/api/lightly_studio_local/index.ts';
    import MenuItem from '../MenuItem/MenuItem.svelte';
    import { ExtensionSlot } from '#lib/extensions/index.ts';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    const {
        collection
    }: {
        collection: CollectionView;
    } = $props();

    const { setCollection } = useGlobalStorage();

    $effect(() => {
        // update the collections hashmap
        function addCollectionRecursive(collection: CollectionView) {
            setCollection(collection);

            collection.children?.map((child) => {
                addCollectionRecursive(child);
            });
        }

        addCollectionRecursive(collection);
    });

    // Get datasetId from URL params (always available in routes where NavigationMenu is used)
    const datasetId = $derived(page.params.dataset_id!);

    const currentCollectionId = $derived(page.params.collection_id);

    const navigationPath = $derived(
        currentCollectionId ? findNavigationPath(collection, currentCollectionId) : null
    );

    const breadcrumbLevels: BreadcrumbLevel[] = $derived(
        buildBreadcrumbLevels(navigationPath, collection, currentCollectionId, datasetId)
    );
    // A level without a view is dropped, so the root collection can have no level.
    const rootLevel = $derived(
        breadcrumbLevels.find((level) => level.collectionId === collection.collection_id)
    );
    const otherLevels = $derived(breadcrumbLevels.filter((level) => level !== rootLevel));

    const { user } = useAuth();
</script>

<div class="flex gap-2" data-testid="navigation-menu">
    {#if user}
        <MenuItem
            item={{
                title: 'Datasets',
                id: 'datasets',
                href: '/workspace/datasets',
                isSelected: false,
                icon: LayoutDashboard
            }}
        />
    {/if}

    {#if rootLevel}
        <ExtensionSlot
            name="nav.collection"
            props={{ collectionId: rootLevel.collectionId, title: rootLevel.selected.title }}
        >
            {#snippet children(title?: string)}
                <MenuItem
                    item={rootLevel.selected}
                    label={title}
                    siblings={rootLevel.siblings.length > 1 ? rootLevel.siblings : []}
                />
            {/snippet}
        </ExtensionSlot>
    {/if}

    {#each otherLevels as level (level.selected.id)}
        <MenuItem
            item={level.selected}
            siblings={level.siblings.length > 1 ? level.siblings : []}
        />
    {/each}
</div>
