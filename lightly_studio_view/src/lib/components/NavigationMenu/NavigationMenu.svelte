<script lang="ts">
    import type { BreadcrumbLevel } from './types';
    import { findNavigationPath, buildBreadcrumbLevels } from './utils';
    import { page } from '$app/state';
    import LayoutDashboard from '@lucide/svelte/icons/layout-dashboard';
    import { type CollectionView } from '$lib/api/lightly_studio_local';
    import MenuItem from '../MenuItem/MenuItem.svelte';
    import { ExtensionSlot } from '$lib/extensions';
    import { useGlobalStorage } from '$lib/hooks/useGlobalStorage';
    import useAuth from '$lib/hooks/useAuth/useAuth';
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
    const rootLevel = $derived(breadcrumbLevels[0]);
    const otherLevels = $derived(breadcrumbLevels.slice(1));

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
            props={{ collection, title: rootLevel.selected.title }}
        >
            {#snippet children(title)}
                <MenuItem
                    item={{ ...rootLevel.selected, title: title ?? rootLevel.selected.title }}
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
