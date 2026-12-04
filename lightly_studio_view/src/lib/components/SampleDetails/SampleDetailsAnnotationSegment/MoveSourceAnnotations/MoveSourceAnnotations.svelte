<script lang="ts">
    import * as Popover from '$lib/components/ui/popover';
    import { Tooltip } from '$lib/components/ui/tooltip';
    import { SourceSearchList } from '$lib/components/SampleDetails/SearchList';
    import { useAnnotationCollections, useTags } from '$lib/hooks';
    import FolderInput from '@lucide/svelte/icons/folder-input';
    import { untrack } from 'svelte';
    import { getRememberedTagId, rememberTagId } from './rememberedTag';
    import TagChips from './TagChips/TagChips.svelte';
    import { useMoveSourceAnnotations } from './useMoveSourceAnnotations';

    interface Props {
        collectionId: string;
        sampleId: string;
        /** The tags that the sample has now. */
        sampleTagIds: string[];
        /** The annotation source of the annotations. */
        sourceId: string;
        annotationIds: string[];
        refetch: () => void;
    }

    let { collectionId, sampleId, sampleTagIds, sourceId, annotationIds, refetch }: Props =
        $props();

    const LABEL = 'Move all to another annotation source';
    const sources = useAnnotationCollections(() => ({ collectionId }));
    const { tags } = useTags({ collection_id: untrack(() => collectionId) });
    const { moveAll, isMoving } = useMoveSourceAnnotations(() => ({
        collectionId,
        sampleId,
        sampleTagIds,
        refetch
    }));
    let open = $state(false);
    let tagId = $state(untrack(() => getRememberedTagId(collectionId)));

    const selectTag = (selectedTagId: string | undefined) => {
        tagId = selectedTagId;
        rememberTagId(collectionId, selectedTagId);
    };

    const moveToSource = async (sourceName: string) => {
        const target = sources.data?.find((source) => source.name === sourceName);
        if (!target) return;
        const tag = $tags.find((candidate) => candidate.tag_id === tagId);
        const isMoved = await moveAll({
            annotationIds,
            fromSourceId: sourceId,
            toSource: { id: target.collection_id, name: target.name },
            tag: tag ? { id: tag.tag_id, name: tag.name } : null
        });
        if (isMoved) open = false;
    };
</script>

<Popover.Root bind:open>
    <Tooltip content={LABEL} triggerClass="flex">
        <Popover.Trigger
            class="inline-flex size-7 items-center justify-center rounded-md hover:bg-accent disabled:opacity-50"
            disabled={$isMoving}
            aria-label={LABEL}
            data-testid="move-source-annotations-trigger"
            onclick={(event) => event.stopPropagation()}
        >
            <FolderInput class="size-4" />
        </Popover.Trigger>
    </Tooltip>
    <Popover.Content class="w-64 p-0" align="end">
        <SourceSearchList
            {collectionId}
            excludeSourceId={sourceId}
            heading="Move all to"
            disabled={$isMoving}
            onPick={moveToSource}
            onCancel={() => (open = false)}
        />
        <TagChips tags={$tags} selectedTagId={tagId} onSelect={selectTag} />
    </Popover.Content>
</Popover.Root>
