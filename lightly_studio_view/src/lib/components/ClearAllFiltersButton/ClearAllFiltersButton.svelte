<script lang="ts">
    import { Button } from '#lib/components/Button/index.ts';
    import { Tooltip } from '#lib/components/ui/tooltip/index.ts';
    import FilterX from '@lucide/svelte/icons/filter-x';
    import { useClearAllFilters } from './useClearAllFilters';

    interface Props {
        collectionId: string;
        isCaptions?: boolean;
        isImages: boolean;
        isVideos: boolean;
        isVideoFrames: boolean;
        isMcapSequences?: boolean;
    }

    let {
        collectionId,
        isCaptions = false,
        isImages,
        isVideos,
        isVideoFrames,
        isMcapSequences = false
    }: Props = $props();

    const { hasActiveFilters, clearAllFilters } = $derived(
        useClearAllFilters({
            collectionId,
            isCaptions,
            isImages,
            isVideos,
            isVideoFrames,
            isMcapSequences
        })
    );
</script>

{#if $hasActiveFilters}
    <Tooltip content="Clear all filters" position="bottom" class="w-max">
        <Button
            variant="ghost"
            icon={FilterX}
            ariaLabel="Clear all filters"
            buttonProps={{
                onclick: clearAllFilters,
                'data-testid': 'clear-all-filters',
                class: 'size-6 p-0'
            }}
        />
    </Tooltip>
{/if}
