<script lang="ts">
    import { useSidePanelTabs } from '#lib/components/SidePanelTabs/index.ts';
    import type { GridType } from '#lib/types.ts';
    import Segment from '#lib/components/Segment/Segment.svelte';
    import { FilterList } from '#lib/components/FilterList/index.ts';
    import type { TagView } from '#lib/services/types.ts';
    import { useTags } from '#lib/hooks/useTags/useTags.js';
    import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
    import {
        createTag,
        createTagWithSamplesByFilter,
        addSampleIdsToTagId,
        addSamplesToTagByFilter,
        deleteTag,
        renameTag
    } from '#lib/api/lightly_studio_local/index.ts';
    import TagAssignInput from './TagAssignInput.svelte';
    import TagRenameInput from './TagRenameInput.svelte';
    import TagActionMenu from './TagActionMenu.svelte';
    import { toast } from 'svelte-sonner';
    import { get } from 'svelte/store';
    import { useInvalidateAnnotationGridQueries, usePostHog } from '#lib/hooks/index.ts';
    import useAuth from '#lib/hooks/useAuth/useAuth.ts';
    import { hasMinimumRole } from '#lib/hooks/useAuth/hasMinimumRole.ts';

    let {
        collection_id,
        gridType,
        supportsSampling = false,
        allowAssign = true
    }: {
        collection_id: string;
        gridType: GridType;
        supportsSampling?: boolean;
        /** Set to false for views without a selection to assign tags to, so they only filter. */
        allowAssign?: boolean;
    } = $props();

    const { open } = useSidePanelTabs({ getCollectionId: () => collection_id });
    const isAnnotationGrid = $derived(gridType === 'annotations');

    const {
        tags,
        tagsSelected,
        tagSelectionToggle,
        setTagsSelected,
        filterToTag,
        loadTags,
        clearTagSelected
    } = useTags({ collection_id: () => collection_id });

    const tagById = $derived(new Map($tags.map((tag) => [tag.tag_id, tag])));
    const tagItems = $derived(
        $tags.map((tag) => ({
            id: tag.tag_id,
            label: tag.name,
            selected: $tagsSelected.has(tag.tag_id)
        }))
    );

    const {
        getSelectedSampleIds,
        selectedSampleAnnotationCropIds,
        getSelectAllSnapshot,
        getSelectAllAnnotationSnapshot
    } = useGlobalStorage();

    const selectedSampleIds = $derived(getSelectedSampleIds(collection_id));
    const hasSelection = $derived(
        isAnnotationGrid
            ? ($selectedSampleAnnotationCropIds[collection_id]?.size ?? 0) > 0
            : $selectedSampleIds.size > 0
    );
    const selectedIds = $derived(
        isAnnotationGrid
            ? ($selectedSampleAnnotationCropIds[collection_id] ?? new Set<string>())
            : $selectedSampleIds
    );

    const { trackEvent } = usePostHog();
    const invalidateGridQueries = useInvalidateAnnotationGridQueries();

    // "Show on thumbnails" can show the tags of each sample, so the grids load again too.
    function refreshAfterTagChange() {
        loadTags();
        invalidateGridQueries(collection_id);
    }
    const { user } = useAuth();
    const canManageTags = $derived(hasMinimumRole(user?.role, 'labeler'));

    let assignBusy = $state(false);
    let deletingTagId = $state<string | null>(null);
    let editingTagId = $state<string | null>(null);
    let renamingTagId = $state<string | null>(null);
    let openActionsTagId = $state<string | null>(null);
    let suppressCloseAutoFocusTagId = $state<string | null>(null);

    // Tag by filter when the selection is still an unmodified select-all (do not send
    // a potentially large ID list), else fall back to the ID-list path.
    function getSelectAllFilter() {
        const snapshot = get(
            isAnnotationGrid
                ? getSelectAllAnnotationSnapshot(collection_id)
                : getSelectAllSnapshot(collection_id)
        );
        return snapshot?.size === selectedIds.size ? snapshot.filter : null;
    }

    function assignSelectionToTag(tag_id: string) {
        const filter = getSelectAllFilter();
        if (filter) {
            return addSamplesToTagByFilter({ path: { collection_id, tag_id }, body: { filter } });
        }
        return addSampleIdsToTagId({
            path: { collection_id, tag_id },
            body: { sample_ids: [...selectedIds] }
        });
    }

    // One request, so that a refused assignment does not leave an empty tag.
    function createTagWithSelection(name: string) {
        const filter = getSelectAllFilter();
        if (filter) {
            return createTagWithSamplesByFilter({
                path: { collection_id },
                body: { name, filter }
            });
        }
        return createTag({
            path: { collection_id },
            body: { name, sample_ids: [...selectedIds] }
        });
    }

    async function handleAssign(name: string) {
        assignBusy = true;
        const snapshotCount = selectedIds.size;

        function trackTagged(isNewTag: boolean) {
            try {
                trackEvent('samples_tagged', {
                    collection_id,
                    grid_type: gridType,
                    sample_count: snapshotCount,
                    is_new_tag: isNewTag
                });
            } catch (e) {
                console.error('Failed to track samples_tagged event', e);
            }
        }

        try {
            const existingTag = $tags.find(
                (t: TagView) => t.name.toLowerCase() === name.toLowerCase()
            );
            if (existingTag) {
                const response = await assignSelectionToTag(existingTag.tag_id);
                if (response.error) {
                    toast.error('Failed to assign tag. Please try again.');
                    return;
                }
                trackTagged(false);
            } else {
                const response = await createTagWithSelection(name);
                if (response.error) {
                    toast.error('Failed to create tag. Please try again.');
                    return;
                }
                trackTagged(true);
            }
            refreshAfterTagChange();
        } catch (error) {
            console.error('Failed to assign tag', error);
            toast.error('Failed to assign tag. Please try again.');
        } finally {
            assignBusy = false;
        }
    }

    async function handleDeleteTag(tag: TagView, event: MouseEvent) {
        event.stopPropagation();

        if (deletingTagId) {
            return;
        }

        deletingTagId = tag.tag_id;

        try {
            const response = await deleteTag({
                path: { collection_id, tag_id: tag.tag_id }
            });

            if (response.error) {
                throw new Error('Failed to delete tag.');
            }

            clearTagSelected(tag.tag_id);
            refreshAfterTagChange();
            toast.success('Tag deleted successfully');
        } catch {
            toast.error('Failed to delete tag. Please try again.');
        } finally {
            deletingTagId = null;
        }
    }

    function sampleTag(tagId: string) {
        openActionsTagId = null;
        filterToTag(tagId);
        open('sampling', 'tag_menu');
    }

    async function openRename(tag: TagView, event: MouseEvent) {
        event.stopPropagation();
        if (deletingTagId || renamingTagId) {
            return;
        }
        suppressCloseAutoFocusTagId = tag.tag_id;
        openActionsTagId = null;
        editingTagId = tag.tag_id;
    }

    function cancelRename() {
        editingTagId = null;
    }

    async function handleRename(tag: TagView, newName: string) {
        renamingTagId = tag.tag_id;

        try {
            const response = await renameTag({
                path: { collection_id, tag_id: tag.tag_id },
                body: { name: newName }
            });

            if (response.error) {
                throw new Error('Failed to rename tag.');
            }

            cancelRename();
            refreshAfterTagChange();
        } catch {
            toast.error('Failed to rename tag. Please try again.');
        } finally {
            renamingTagId = null;
        }
    }
</script>

<Segment title="Tags">
    <div class="mb-3 w-full space-y-2">
        <FilterList
            items={tagItems}
            onToggle={tagSelectionToggle}
            onSelectionChange={setTagsSelected}
            testId="tags-menu"
            showSearch
            searchPlaceholder="Search tags…"
            emptyText="No tags yet"
            customRowId={editingTagId}
            paged={false}
        >
            {#snippet customRow(item)}
                {@const tag = tagById.get(item.id)!}
                <TagRenameInput
                    {tag}
                    {renamingTagId}
                    tagsSelected={$tagsSelected}
                    onTagSelectionToggle={tagSelectionToggle}
                    onSave={handleRename}
                    onCancel={cancelRename}
                />
            {/snippet}
            {#snippet trailing(item)}
                {@const tag = tagById.get(item.id)!}
                {#if canManageTags}
                    <TagActionMenu
                        {tag}
                        open={openActionsTagId === tag.tag_id}
                        {deletingTagId}
                        {renamingTagId}
                        onOpenChange={(open) => {
                            openActionsTagId = open ? tag.tag_id : null;
                        }}
                        onCloseAutoFocus={(event) => {
                            if (suppressCloseAutoFocusTagId === tag.tag_id) {
                                event.preventDefault();
                                suppressCloseAutoFocusTagId = null;
                            }
                        }}
                        onSample={supportsSampling ? sampleTag : undefined}
                        onRename={openRename}
                        onDelete={handleDeleteTag}
                    />
                {/if}
            {/snippet}
        </FilterList>

        {#if canManageTags && allowAssign}
            <TagAssignInput
                options={$tags}
                {hasSelection}
                busy={assignBusy}
                onSelect={handleAssign}
            />
        {/if}
    </div>
</Segment>
