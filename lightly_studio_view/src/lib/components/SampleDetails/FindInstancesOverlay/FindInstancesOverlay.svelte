<script lang="ts">
    import type { ComponentProps } from 'svelte';
    import { isOverlayTarget, isTextInputTarget } from '#lib/utils/index.ts';
    import SampleAnnotationRect from '#lib/components/SampleDetails/SampleAnnotationRect/SampleAnnotationRect.svelte';
    import AnnotationPreview from '#lib/components/SampleDetails/AnnotationPreview/AnnotationPreview.svelte';
    import NormalizedBoxRect from '#lib/components/SampleDetails/NormalizedBoxRect/NormalizedBoxRect.svelte';
    import ExampleBoxTag from './ExampleBoxTag/ExampleBoxTag.svelte';
    import { useDragBox } from '#lib/components/SampleDetails/useDragBox/useDragBox.svelte.ts';
    import { PreviewDeleteButton } from '#lib/components/SampleDetails/PreviewDeleteButton/index.ts';
    import type { useFindInstances } from './useFindInstances.svelte';

    type SaveAs = ComponentProps<typeof AnnotationPreview>['saveAs'];

    interface Props {
        sample: { width: number; height: number };
        scale: number;
        // Lets pan events through while keeping the boxes and results.
        isPanning: boolean;
        interactionRect?: SVGRectElement | null;
        saveAs: SaveAs;
        isDrawingBox: boolean;
        onDrawEnd: () => void;
        // Owned by the parent, so the pop-up reads the same boxes and results.
        instances: ReturnType<typeof useFindInstances>;
    }

    let {
        sample,
        scale,
        isPanning,
        interactionRect = $bindable(),
        saveAs,
        isDrawingBox,
        onDrawEnd,
        instances
    }: Props = $props();

    const drag = useDragBox(() => ({ interactionRect }));

    // Drawing can end during a drag, e.g. by Find, and the draft box must not stay.
    $effect(() => {
        if (!isDrawingBox) drag.cancel();
    });

    // Captured before the panel's handler, so Escape ends the drawing, then clears the boxes
    // and results, and only then closes the tool.
    const onKeyDown = (event: KeyboardEvent) => {
        if (isTextInputTarget(event.target) || isOverlayTarget(event.target)) return;
        if (event.key !== 'Escape') return;
        if (isDrawingBox) {
            onDrawEnd();
        } else if (instances.boxes.length > 0 || instances.predictions.length > 0) {
            instances.clear();
        } else {
            return;
        }
        event.stopImmediatePropagation();
    };

    const onPointerUp = (event: PointerEvent & { currentTarget: SVGRectElement }) => {
        const { box } = drag.onPointerUp(event);
        // A click without a drag keeps the tool open.
        if (!box) return;
        instances.addBox(box);
        onDrawEnd();
    };

    const onPointerCancel = (event: PointerEvent & { currentTarget: SVGRectElement }) => {
        drag.onPointerCancel(event);
        onDrawEnd();
    };
</script>

<svelte:window onkeydowncapture={onKeyDown} />

{#each instances.predictions as preview (preview)}
    <AnnotationPreview {preview} image={sample} {saveAs} />
{/each}
{#if drag.box}
    <NormalizedBoxRect box={drag.box} image={sample} dashed />
{/if}
{#each instances.boxes as box (box)}
    <NormalizedBoxRect {box} image={sample} dashed />
{/each}
<!-- After all boxes, so an overlapping box does not cover a tag. -->
{#each instances.boxes as box, index (box)}
    <ExampleBoxTag {box} image={sample} number={index + 1} {scale} />
{/each}
{#if isDrawingBox}
    <SampleAnnotationRect
        bind:interactionRect
        {sample}
        cursor="crosshair"
        pointerEvents={isPanning ? 'none' : 'all'}
        onpointerdown={drag.onPointerDown}
        onpointermove={drag.onPointerMove}
        onpointerup={onPointerUp}
        onpointercancel={onPointerCancel}
    />
{/if}
<!-- After the interaction rect, so the delete buttons stay clickable. -->
{#each instances.predictions as preview, index (preview)}
    <PreviewDeleteButton
        bbox={preview.bbox}
        label="Delete instance"
        {index}
        {scale}
        disabled={instances.isSaving}
        onDelete={() => instances.removePrediction(preview)}
    />
{/each}
