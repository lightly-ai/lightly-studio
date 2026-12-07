<script lang="ts">
    import type { AnnotationView } from '$lib/api/lightly_studio_local';
    import { SampleAnnotationLabel } from '$lib/components';
    import type { SavePolygon } from '$lib/hooks';
    import { getColorByLabel, getPartsBox, type ImageBounds } from '$lib/utils';
    import PolygonEdgeSplitHandles from './PolygonEdgeSplitHandles/PolygonEdgeSplitHandles.svelte';
    import PolygonPartFills from './PolygonPartFills/PolygonPartFills.svelte';
    import PolygonVertexHandles from './PolygonVertexHandles/PolygonVertexHandles.svelte';
    import { usePolygonDeleteKey } from './usePolygonDeleteKey';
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

    const deleteKey = usePolygonDeleteKey({
        getAnnotation: () => annotation,
        getCollectionId: () => collectionId,
        getParts: () => parts,
        getSelection: () => selection,
        save: (input) => save(input),
        refetch: () => refetch(),
        select: editSelection.select
    });

    /** Delete or Backspace deletes the selection. Returns whether the layer used the key. */
    export function handleKeyDown(event: KeyboardEvent): boolean {
        return deleteKey.handleKeyDown(event);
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
    <PolygonEdgeSplitHandles
        {parts}
        {selectedPartIndex}
        {scale}
        {colorStroke}
        {isInteractive}
        dragCallbacks={dragPreview.dragCallbacks}
        onInsertVertex={editSelection.selectVertex}
    />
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
