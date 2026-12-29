<script lang="ts">
    import type { ApplyParams } from '#lib/components/PointCloudLabelingWorkspace/useApplyTrackDimensions/index.ts';
    import type { CuboidAnnotation } from '#lib/components/PointCloudLabelingWorkspace/domain/index.ts';
    import type { useUpdateCuboidAnnotation } from '#lib/components/PointCloudLabelingWorkspace/useUpdateCuboidAnnotation/index.ts';
    import PointCloudAnnotationDetails from '#lib/components/PointCloudLabelingWorkspace/CuboidLayer/PointCloudAnnotationDetails/index.ts';
    import AnnotationEgoDistance from '#lib/components/PointCloudLabelingWorkspace/CuboidLayer/PointCloudAnnotationDetails/AnnotationEgoDistance/index.ts';
    import { AttributeValues } from '#lib/components/AttributeValues/index.ts';
    import PointCloudAnnotationHeader from './PointCloudAnnotationHeader';
    import { cn } from '#lib/utils/index.ts';
    import type { ComponentProps } from 'svelte';
    import {
        countPointsInsideCuboid,
        type PointBatch
    } from '#lib/components/PointCloudViewer/index.ts';

    interface Props {
        /** Cuboid displayed by this row. */
        cuboid: CuboidAnnotation;
        /** Display color resolved from the cuboid's annotation class. */
        color: string;
        /** Display name resolved from the cuboid's annotation class. */
        className: string;
        /** Whether this row's details are visible. */
        isSelected: boolean;
        /** Human-readable annotation source name, when available. */
        annotationSourceName?: string;
        /** When true, numeric fields in the detail panel become editable. */
        editable?: boolean;
        /** Track IDs already assigned to other annotations on the same frame. */
        occupiedTrackIds?: ReadonlySet<string>;
        /** Toggles the row's expanded state. */
        onToggle: (cuboidId: string) => void;
        /** Called when the user commits a geometry change in the detail panel. */
        onCuboidTransform?: ReturnType<typeof useUpdateCuboidAnnotation>['handleCuboidTransform'];
        /** Called when the user selects a new annotation class for this cuboid. */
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
        /** Deletes this cuboid annotation. */
        onDelete?: (cuboidId: string) => void;
        /** Whether the cuboid is hidden in the scene. */
        isHidden?: boolean;
        /** True while the source is hidden, so the row toggle cannot show the cuboid. */
        isVisibilityLocked?: boolean;
        /** Hides or shows the track of this cuboid. */
        onToggleVisibility?: (cuboid: CuboidAnnotation) => void;
        /** Whether the cuboid is locked: the row stays selectable, but is read-only. */
        isLocked?: boolean;
        /** Locks or unlocks the track of this cuboid. */
        onToggleLock?: (cuboid: CuboidAnnotation) => void;
        /** Flat distance from the ego; omitted while the ego range is off. */
        distance?: ComponentProps<typeof AnnotationEgoDistance>;
        /** Point cloud of the tick; the details show how many points lie inside the cuboid. */
        pointBatch?: PointBatch;
    }

    let {
        cuboid,
        color,
        className,
        isSelected,
        annotationSourceName,
        editable = false,
        occupiedTrackIds,
        onToggle,
        onCuboidTransform,
        onLabelChange,
        onTrackChange,
        onApplyDimensions,
        isApplyingDimensions = false,
        onDelete,
        isHidden = false,
        isVisibilityLocked = false,
        onToggleVisibility,
        isLocked = false,
        onToggleLock,
        distance,
        pointBatch
    }: Props = $props();

    const canEdit = $derived(editable && !isLocked);

    // Only the expanded row counts, because the count visits every point.
    const pointCount = $derived(
        isSelected && pointBatch ? countPointsInsideCuboid(pointBatch, cuboid) : undefined
    );

    function handleAnnotationChange(
        updated: Pick<CuboidAnnotation, 'center' | 'size' | 'rotation'>
    ) {
        onCuboidTransform?.({
            annotationId: cuboid.id,
            frameId: cuboid.frameId,
            center: updated.center,
            size: updated.size,
            rotation: updated.rotation
        });
    }
</script>

<div
    class={cn(
        'rounded-sm transition-colors',
        isSelected ? 'border border-accent-foreground/20 bg-accent' : 'bg-card hover:bg-accent/50',
        isHidden && 'opacity-60'
    )}
>
    <PointCloudAnnotationHeader
        collectionId={cuboid.annotationSourceId}
        {color}
        {className}
        trackNumber={cuboid.trackNumber}
        {isSelected}
        editable={canEdit}
        onToggle={() => onToggle(cuboid.id)}
        onLabelChange={(className) =>
            onLabelChange?.(cuboid.id, className, cuboid.annotationSourceId)}
        onDelete={onDelete && !isLocked ? () => onDelete(cuboid.id) : undefined}
        {isHidden}
        {isVisibilityLocked}
        onToggleVisibility={onToggleVisibility ? () => onToggleVisibility(cuboid) : undefined}
        {isLocked}
        onToggleLock={editable && onToggleLock ? () => onToggleLock(cuboid) : undefined}
    />
    {#if isSelected}
        <div class="px-2 pb-3 pt-1">
            <PointCloudAnnotationDetails
                {annotationSourceName}
                annotation={{ ...cuboid, annotationClassName: className }}
                editable={canEdit}
                {pointCount}
                {occupiedTrackIds}
                onAnnotationChange={handleAnnotationChange}
                {onTrackChange}
                onApplyDimensions={onApplyDimensions && cuboid.trackId
                    ? () =>
                          onApplyDimensions({
                              annotationId: cuboid.id,
                              trackId: cuboid.trackId!,
                              annotationSourceId: cuboid.annotationSourceId
                          })
                    : undefined}
                {isApplyingDimensions}
            />
            <div class="mt-3 text-sm text-diffuse-foreground empty:hidden">
                <AttributeValues values={cuboid.attributeValues} />
            </div>
            {#if distance}
                <dl class="mt-3 text-diffuse-foreground">
                    <AnnotationEgoDistance
                        meters={distance.meters}
                        isBeyondRange={distance.isBeyondRange}
                    />
                </dl>
            {/if}
        </div>
    {/if}
</div>
