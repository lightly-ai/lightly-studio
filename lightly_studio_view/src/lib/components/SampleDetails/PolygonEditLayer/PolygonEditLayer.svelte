<script lang="ts">
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { SampleAnnotationLabel } from '$lib/components';
    import {
        useAnnotationLabelContext,
        useDeleteAnnotationWithUndo,
        type SavePolygon
    } from '$lib/hooks';
    import { getColorByLabel, getPartsBox, isDeleteKey, type ImageBounds } from '$lib/utils';
    import { getPolygonDeleteEdit } from './getPolygonDeleteEdit';
    import PolygonEdgeSplitHandle from './PolygonEdgeSplitHandle/PolygonEdgeSplitHandle.svelte';
    import PolygonPartFills from './PolygonPartFills/PolygonPartFills.svelte';
    import PolygonVertexHandles from './PolygonVertexHandles/PolygonVertexHandles.svelte';
    import { usePolygonDragPreview } from './usePolygonDragPreview.svelte';
    import { usePolygonEditSelection } from './usePolygonEditSelection.svelte';

    interface Props {
        annotation: AnnotationView;
        collectionId: string;
        scale: number;
        bounds: ImageBounds;
        colorStroke: string;
        colorFill: string;
        /** The custom alpha of the class, as `SampleAnnotation` applies it. */
        customAlpha?: number;
        colorText: ReturnType<typeof getColorByLabel>;
        save: SavePolygon;
        refetch: () => void;
        /** false while drawing, while Shift adds a part, or during a Space pan. */
        isInteractive: boolean;
        showLabel: boolean;
    }

    const {
        annotation,
        collectionId,
        scale,
        bounds,
        colorStroke,
        colorFill,
        customAlpha = 1,
        colorText,
        save,
        refetch,
        isInteractive,
        showLabel
    }: Props = $props();

    const dragPreview = usePolygonDragPreview({
        getAnnotationParts: () => annotation.polygon_details?.polygons ?? [],
        getBounds: () => bounds,
        onCommit: (previous, next, edit) =>
            void save({ annotationId: annotation.sample_id, previous, next, edit })
    });
    const parts = $derived(dragPreview.parts);
    const editSelection = usePolygonEditSelection({
        getAnnotationId: () => annotation.sample_id,
        getParts: () => parts
    });

    const selection = $derived(editSelection.selection);
    const selectedPartIndex = $derived(
        selection.level === 'annotation' ? null : selection.partIndex
    );
    const selectedVertex = $derived(selection.level === 'vertex' ? selection : null);
    const labelBox = $derived(getPartsBox(parts));

    const { context: labelContext, setAnnotationId } = useAnnotationLabelContext();
    const { deleteWithUndo } = useDeleteAnnotationWithUndo(() => collectionId);

    // `annotation` is the displayed one, so the undo of the delete restores the shown parts.
    const deleteAnnotation = async () => {
        const annotationId = annotation.sample_id;
        const isDeleted = await deleteWithUndo(annotation, refetch);
        if (isDeleted && labelContext.annotationId === annotationId) setAnnotationId(null);
    };

    /** Delete or Backspace deletes the selection. Returns whether the layer used the key. */
    export function handleKeyDown(event: KeyboardEvent): boolean {
        if (!isDeleteKey(event)) return false;
        const deleteEdit = getPolygonDeleteEdit(parts, selection);
        if (deleteEdit === null) {
            void deleteAnnotation();
            return true;
        }
        const { next, edit } = deleteEdit;
        void save({ annotationId: annotation.sample_id, previous: parts, next, edit });
        editSelection.select(deleteEdit.selection);
        return true;
    }
</script>

<g
    data-testid="polygon-edit-layer"
    data-annotation-label={annotation.annotation_label.annotation_label_name}
    data-annotation-id={annotation.sample_id}
>
    {#if showLabel}
        <SampleAnnotationLabel
            coordinates={[labelBox.x, labelBox.y]}
            {colorText}
            label={annotation.annotation_label.annotation_label_name}
            trackId={annotation.object_track_number}
            confidence={annotation.confidence}
        />
    {/if}
    <PolygonPartFills
        {parts}
        {selectedPartIndex}
        {colorStroke}
        {colorFill}
        fillAlpha={customAlpha}
        {isInteractive}
        dragCallbacks={dragPreview.dragCallbacks}
        onSelectPart={editSelection.selectPart}
    />
    {#each parts as part, partIndex (partIndex)}
        {#if selectedPartIndex === null || partIndex === selectedPartIndex}
            {#each part as start, edgeStartIndex (edgeStartIndex)}
                <PolygonEdgeSplitHandle
                    {start}
                    end={part[(edgeStartIndex + 1) % part.length]}
                    {partIndex}
                    {edgeStartIndex}
                    {scale}
                    {colorStroke}
                    {isInteractive}
                    dragCallbacks={dragPreview.dragCallbacks}
                    onInsertVertex={editSelection.selectVertex}
                />
            {/each}
        {/if}
    {/each}
    <PolygonVertexHandles
        {parts}
        {selectedPartIndex}
        {selectedVertex}
        {scale}
        {colorStroke}
        {isInteractive}
        dragCallbacks={dragPreview.dragCallbacks}
        onSelectVertex={editSelection.selectVertex}
    />
</g>
