<script lang="ts">
    /// <reference types="svelte/elements" />
    import type { SVGAttributes } from 'svelte/elements';
    import { isInputElement } from '#lib/utils/index.ts';

    type SampleAnnotationRectProps = {
        sample: {
            width: number;
            height: number;
        };
        interactionRect?: SVGRectElement | undefined | null;
        cursor: 'auto' | 'crosshair' | 'pointer' | 'copy';
        pointerEvents?: 'all' | 'none';
    } & SVGAttributes<SVGRectElement>;

    let {
        sample,
        interactionRect = $bindable<SVGRectElement>(),
        cursor = 'crosshair',
        pointerEvents = 'all',
        onclick,
        onpointermove,
        onpointerleave,
        onpointerdown,
        onpointerup,
        onpointercancel,
        onkeydown
    }: SampleAnnotationRectProps = $props();

    // The focused element keeps focus until after pointerdown. Blur a focused field first, so it
    // applies a typed value, such as the brush size, before the tool uses it.
    const handlePointerDown: SampleAnnotationRectProps['onpointerdown'] = (event) => {
        if (isInputElement(document.activeElement)) (document.activeElement as HTMLElement).blur();
        onpointerdown?.(event);
    };
</script>

<rect
    bind:this={interactionRect}
    width={sample.width}
    height={sample.height}
    fill="transparent"
    pointer-events={pointerEvents}
    style={`outline: 0; cursor: ${cursor}`}
    tabindex="0"
    role="button"
    {onclick}
    {onpointermove}
    {onpointerleave}
    onpointerdown={handlePointerDown}
    {onpointerup}
    {onpointercancel}
    {onkeydown}
/>
