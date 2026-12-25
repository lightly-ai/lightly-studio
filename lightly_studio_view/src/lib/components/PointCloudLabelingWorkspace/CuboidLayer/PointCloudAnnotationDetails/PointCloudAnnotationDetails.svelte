<script lang="ts">
    import { createAnnotationDetails } from './pointCloudAnnotationDetails';
    import { useAnnotationDetailsEditing } from './useAnnotationDetailsEditing.svelte';
    import AnnotationGeometryGroup from './AnnotationGeometryGroup';
    import { Typography } from '#lib/components/Typography/index.ts';
    import AnnotationTrackDetails from './AnnotationTrackDetails';
    import { Button } from '#lib/components/ui/button/index.ts';

    type AnnotationInput = Parameters<typeof createAnnotationDetails>[0]['annotation'] & {
        id: string;
        trackId: string | null;
        parentTrackNumber: number | null;
        parentTrackClassName: string | null;
        annotationSourceId: string;
        annotationClassName?: string | null;
    };

    interface Props {
        /** Cuboid whose metadata is displayed. */
        annotation: AnnotationInput;
        /** Human-readable annotation source name, when available. */
        annotationSourceName?: string;
        /** When true, numeric fields become editable inputs. */
        editable?: boolean;
        /** Number of points of the cloud inside the cuboid; hidden when omitted. */
        pointCount?: number;
        /** Track IDs already assigned to other annotations on the same frame. */
        occupiedTrackIds?: ReadonlySet<string>;
        /** Called with the full updated annotation when a field is committed. */
        onAnnotationChange?: (annotation: AnnotationInput) => void;
        /** Called after the annotation's track assignment changes. */
        onTrackChange?: () => Promise<void>;
        /** Gives every cuboid of the track the dimensions of this cuboid. */
        onApplyDimensions?: () => void;
        /** True while the dimensions of a track are applied. */
        isApplyingDimensions?: boolean;
    }

    let {
        annotation,
        annotationSourceName,
        editable = false,
        pointCount,
        occupiedTrackIds = new Set(),
        onAnnotationChange,
        onTrackChange,
        onApplyDimensions,
        isApplyingDimensions = false
    }: Props = $props();
    const details = $derived(createAnnotationDetails({ annotation, annotationSourceName }));
    const canApplyDimensions = $derived(editable && !!annotation.trackId && !!onApplyDimensions);
    const editing = useAnnotationDetailsEditing(
        () => annotation,
        (updated) => onAnnotationChange?.(updated as AnnotationInput)
    );
</script>

<dl class="space-y-3 text-diffuse-foreground" data-testid="point-cloud-annotation-details">
    <AnnotationGeometryGroup
        title="Location:"
        group="location"
        fields={['x', 'y', 'z']}
        labels={['X', 'Y', 'Z']}
        displayValues={details.location}
        step={0.01}
        {editable}
        {editing}
    />
    <AnnotationGeometryGroup
        title="Dimensions (m):"
        group="dimension"
        fields={['l', 'w', 'h']}
        labels={['L', 'W', 'H']}
        displayValues={details.dimensions}
        step={0.01}
        min={0.01}
        {editable}
        {editing}
        action={canApplyDimensions ? applyAction : undefined}
    />
    {#snippet applyAction()}
        <Button
            variant="outline"
            size="sm"
            disabled={isApplyingDimensions}
            onclick={onApplyDimensions}
        >
            {isApplyingDimensions ? 'Applying dimensions…' : 'Apply dimensions to track'}
        </Button>
    {/snippet}
    <AnnotationGeometryGroup
        title="Rotation:"
        group="rotation"
        fields={['rx', 'ry', 'rz']}
        labels={['rx', 'ry', 'rz']}
        displayValues={details.rotation}
        step={0.1}
        suffix="°"
        {editable}
        {editing}
    />

    {#if pointCount !== undefined}
        <div class="grid grid-cols-[5rem_1fr] gap-x-2">
            <Typography component="dt" variant="body2">Point count:</Typography>
            <Typography component="dd" variant="body2">
                <span data-testid="point-cloud-annotation-point-count">
                    {pointCount.toLocaleString()}
                </span>
            </Typography>
        </div>
    {/if}

    {#if details.annotationSourceName}
        <div class="grid grid-cols-[5rem_1fr] gap-x-2">
            <Typography component="dt" variant="body2">Annotation source:</Typography>
            <Typography component="dd" variant="body2">{details.annotationSourceName}</Typography>
        </div>
    {/if}

    <AnnotationTrackDetails
        annotationId={annotation.id}
        annotationSourceId={annotation.annotationSourceId}
        trackId={annotation.trackId}
        annotationClassName={annotation.annotationClassName ?? null}
        trackNumber={details.trackNumber}
        parentTrackNumber={annotation.parentTrackNumber}
        parentTrackClassName={annotation.parentTrackClassName}
        {editable}
        {occupiedTrackIds}
        {onTrackChange}
    />
</dl>
