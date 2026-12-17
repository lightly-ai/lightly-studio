<script lang="ts">
    import { Grid } from '$lib/components/Grid';
    import { GridContainer } from '$lib/components/GridContainer';
    import { GridItem } from '$lib/components/GridItem';
    import { McapSequenceGridItem } from '$lib/components/McapSequenceGridItem';
    import { MCAP_TILE_FIELD_GRID } from '$lib/components/TileFieldsMenu';
    import { SampleGridItemSlot } from '$lib/extensions';
    import { useGlobalStorage, useTileFields } from '$lib/hooks';
    import { getLoadedPageItems, TILE_FIELD_FILENAME } from '$lib/utils';
    import type {
        McapSequenceFrame,
        WorkflowStatus
    } from '$lib/api/lightly_studio_local/types.gen';

    interface McapSequence {
        sampleId: string;
        fileName: string;
        sampleCount: number;
        sequenceFrame: McapSequenceFrame | null | undefined;
        similarityScore?: number | null;
        workflowState?: WorkflowStatus | null;
    }

    interface Props {
        collectionId: string;
        sequences: McapSequence[];
        selectedSampleIds?: Set<string>;
        isLoading: boolean;
        isEmpty: boolean;
        isError: boolean;
        hasNextPage: boolean;
        isFetchingNextPage: boolean;
        scrollResetKey?: string;
        onLoadMore: () => void;
        /** Click toggles the selection of a sequence. */
        onSequenceSelect?: (sampleId: string, index: number, shiftKey: boolean) => void;
        /** Double click opens a sequence. */
        onSequenceOpen: (sampleId: string) => void;
    }

    let {
        collectionId,
        sequences,
        selectedSampleIds = new Set(),
        isLoading,
        isEmpty,
        isError,
        hasNextPage,
        isFetchingNextPage,
        scrollResetKey,
        onLoadMore,
        onSequenceSelect,
        onSequenceOpen
    }: Props = $props();

    const { shownTileFields } = useTileFields();
    const showFilenames = $derived(
        $shownTileFields(collectionId, MCAP_TILE_FIELD_GRID.defaultFieldIds).includes(
            TILE_FIELD_FILENAME
        )
    );
    const { sampleSize } = useGlobalStorage();
    const columnCount = $derived($sampleSize.width);
</script>

<div class="h-full w-full">
    <GridContainer
        itemCount={sequences.length}
        message={{
            loading: 'Loading sequences...',
            empty: {
                title: 'No sequences found',
                description: "This collection doesn't contain any MCAP sequences."
            }
        }}
        status={{
            loading: isLoading,
            error: isError,
            empty: isEmpty,
            success: !isLoading && !isEmpty && !isError
        }}
        loader={{
            loadMore: onLoadMore,
            disabled: !hasNextPage || isFetchingNextPage,
            loading: isFetchingNextPage
        }}
    >
        {#snippet children({ footer })}
            <Grid
                itemCount={sequences.length}
                {columnCount}
                {scrollResetKey}
                viewportProps={{ 'data-testid': 'mcap-sequences-grid-viewport' }}
                gridProps={{
                    'data-testid': 'mcap-sequences-grid',
                    class: 'dark:[color-scheme:dark]'
                }}
            >
                {#snippet gridItem({ index, style, width, height })}
                    {#if sequences[index]}
                        <GridItem
                            {width}
                            {height}
                            {style}
                            dataTestId={`mcap-sequence-grid-item-button-${sequences[index].sampleId}`}
                            tag={onSequenceSelect !== undefined}
                            isSelected={selectedSampleIds.has(sequences[index].sampleId)}
                            onSelect={(event) =>
                                onSequenceSelect
                                    ? onSequenceSelect(
                                          sequences[index].sampleId,
                                          index,
                                          event.shiftKey
                                      )
                                    : onSequenceOpen(sequences[index].sampleId)}
                            ondblclick={() => onSequenceOpen(sequences[index].sampleId)}
                            ariaLabel={`View MCAP sequence ${index + 1}`}
                        >
                            <McapSequenceGridItem
                                sampleCount={sequences[index].sampleCount}
                                sequenceFrame={sequences[index].sequenceFrame}
                                displayTextOnImage={showFilenames
                                    ? sequences[index].fileName
                                    : undefined}
                                similarityScore={sequences[index].similarityScore}
                                workflowState={sequences[index].workflowState}
                                {width}
                                {height}
                            />
                            <SampleGridItemSlot
                                sampleId={sequences[index].sampleId}
                                pageSampleIds={getLoadedPageItems(sequences, index).map(
                                    (sequence) => sequence.sampleId
                                )}
                                {width}
                            />
                        </GridItem>
                    {/if}
                {/snippet}
                {#snippet footerItem()}
                    {@render footer()}
                {/snippet}
            </Grid>
        {/snippet}
    </GridContainer>
</div>
