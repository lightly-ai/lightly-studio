<script lang="ts">
    import type { ApplyParams } from '#lib/components/PointCloudLabelingWorkspace/useApplyTrackDimensions/index.ts';
    import type {
        AnnotationClass,
        AnnotationSource,
        CuboidAnnotation
    } from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';
    import type { useUpdateCuboidAnnotation } from '#lib/components/PointCloudLabelingWorkspace/useUpdateCuboidAnnotation/index.ts';
    import PointCloudAnnotationList from '#lib/components/PointCloudLabelingWorkspace/CuboidLayer/PointCloudAnnotationList/index.ts';
    import { Segment, SegmentTags } from '#lib/components/index.ts';
    import type { EgoRange } from '#lib/components/PointCloudLabelingWorkspace/EgoRange/index.ts';
    import { ExtensionSlot, type SequenceWorkspaceProps } from '#lib/extensions/index.ts';
    import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';

    interface Props {
        /** Cuboid annotations to display in the list. */
        cuboids?: readonly CuboidAnnotation[];
        /** Classes used to resolve each cuboid's color and name. */
        annotationClasses?: readonly AnnotationClass[];
        /** Sources used to group annotations by origin. */
        annotationSources?: readonly AnnotationSource[];
        /** ID of the currently expanded annotation row; bindable. */
        selectedCuboidId?: string | null;
        /** Sequence sample, the same one as in the sequences grid; hidden until it loads. */
        sequence?: {
            sampleId: string;
            collectionId: string;
            tags: { tag_id?: string; name: string }[];
        };
        /** Reloads the sequence after a tag is added or removed. */
        onSequenceTagsChange?: () => void;
        /** Group sample of the active tick; the tags segment is hidden until it loads. */
        tick?: {
            sampleId: string;
            collectionId: string;
            tags: { tag_id?: string; name: string }[];
            /** True while the tags still belong to the previous tick; editing is blocked. */
            isStale?: boolean;
        };
        /** Reloads the tick after a tag is added or removed. */
        onTagsChange?: () => void;
        /** When true, numeric fields in the selected annotation become editable. */
        editable?: boolean;
        /** Called when the user commits a geometry change in the detail panel. */
        onCuboidTransform?: ReturnType<typeof useUpdateCuboidAnnotation>['handleCuboidTransform'];
        /** Called when the user selects a new annotation class for a cuboid. */
        onLabelChange?: (
            annotationId: string,
            labelName: string,
            annotationSourceId: string
        ) => void;
        /** Called after the annotation's track assignment changes. */
        onTrackChange?: () => Promise<void>;
        /** Gives every cuboid of the track the dimensions of a cuboid. */
        onApplyDimensions?: (params: ApplyParams) => void;
        /** True while the dimensions of a track are applied. */
        isApplyingDimensions?: boolean;
        /** Deletes a cuboid annotation by ID. */
        onDeleteCuboid?: (cuboidId: string) => void;
        /** The source new cuboids go to. */
        targetSourceName?: string | null;
        /** A typed source name that is not created yet. */
        pendingSourceName?: string | null;
        /** Whether no source is picked among several. */
        needsPick?: boolean;
        /** Picks the source for new cuboids. Without it, the panel shows no source picker. */
        onPickSource?: (name: string, options?: { isNew?: boolean }) => void;
        /** True when the cuboid is hidden in the scene. */
        isCuboidHidden?: (cuboid: CuboidAnnotation) => boolean;
        /** True when every cuboid of the source is hidden in the scene. */
        isSourceHidden?: (sourceId: string) => boolean;
        /** Hides or shows the track of a cuboid. */
        onToggleTrackVisibility?: (cuboid: CuboidAnnotation) => void;
        /** Hides or shows every cuboid of a source. */
        onToggleSourceVisibility?: (sourceId: string) => void;
        /** True when the track of the cuboid is locked against edits. */
        isCuboidLocked?: (cuboid: CuboidAnnotation) => boolean;
        /** Locks or unlocks the track of a cuboid. */
        onToggleLock?: (cuboid: CuboidAnnotation) => void;
        /** Range around the ego; annotation rows show their distance while it is set. */
        egoRange?: EgoRange | null;
        /** Point cloud of the tick; the selected annotation shows its points inside the cuboid. */
        pointBatch?: PointBatch;
        /** The sequence on screen; sections registered for the side panel render while it is set. */
        sequenceWorkspace?: SequenceWorkspaceProps;
    }

    let {
        cuboids = [],
        annotationClasses = [],
        annotationSources = [],
        selectedCuboidId = $bindable(null),
        sequence,
        onSequenceTagsChange,
        tick,
        onTagsChange,
        editable = false,
        onCuboidTransform,
        onLabelChange,
        onTrackChange,
        onApplyDimensions,
        isApplyingDimensions = false,
        onDeleteCuboid,
        isCuboidHidden,
        isSourceHidden,
        onToggleTrackVisibility,
        onToggleSourceVisibility,
        isCuboidLocked,
        onToggleLock,
        targetSourceName,
        pendingSourceName,
        needsPick,
        onPickSource,
        egoRange = null,
        pointBatch,
        sequenceWorkspace
    }: Props = $props();
</script>

<div
    class="scrollbar-thin flex h-full flex-col overflow-y-auto bg-background p-3 dark:[color-scheme:dark]"
    data-testid="point-cloud-right-side-panel"
>
    <div class="flex flex-1 flex-col">
        {#if sequence}
            <ExtensionSlot
                name="sample.details.side-panel"
                props={{ sampleId: sequence.sampleId }}
            />
            {#key sequence.sampleId}
                <SegmentTags
                    title="Sequence tags"
                    tags={sequence.tags}
                    collectionId={sequence.collectionId}
                    sampleId={sequence.sampleId}
                    onRefetch={onSequenceTagsChange}
                />
            {/key}
        {/if}
        {#if tick}
            <!-- Stays mounted while the next tick loads to keep the layout steady. -->
            <div inert={tick.isStale} data-testid="point-cloud-tick-tags">
                {#key tick.sampleId}
                    <SegmentTags
                        title="Frame tags"
                        tags={tick.tags}
                        collectionId={tick.collectionId}
                        sampleId={tick.sampleId}
                        onRefetch={onTagsChange}
                    />
                {/key}
            </div>
        {/if}
        {#if sequenceWorkspace}
            <ExtensionSlot name="sequence.side-panel.section" props={sequenceWorkspace} />
        {/if}
        <Segment title="Annotations">
            <PointCloudAnnotationList
                {cuboids}
                {annotationClasses}
                {annotationSources}
                bind:selectedCuboidId
                {editable}
                {onCuboidTransform}
                {onLabelChange}
                {onTrackChange}
                {onApplyDimensions}
                {isApplyingDimensions}
                {onDeleteCuboid}
                sourcePicker={onPickSource
                    ? {
                          targetSourceName: targetSourceName ?? null,
                          pendingSourceName: pendingSourceName ?? null,
                          needsPick: needsPick ?? false,
                          onPick: onPickSource
                      }
                    : undefined}
                {isCuboidHidden}
                {isSourceHidden}
                {onToggleTrackVisibility}
                {egoRange}
                {pointBatch}
                {onToggleSourceVisibility}
                {isCuboidLocked}
                {onToggleLock}
            />
        </Segment>
    </div>
</div>
