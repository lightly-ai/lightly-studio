<script lang="ts">
    import { onDestroy, onMount, untrack } from 'svelte';
    import { useCustomLabelColors } from '#lib/hooks/useCustomLabelColors.ts';
    import { useCustomSourceColors } from '#lib/hooks/index.ts';
    import type { SourceCrop } from '#lib/workers/maskRendererUtils.ts';
    import {
        buildRenderPayload,
        createColorParser,
        type AnnotationCanvasAnnotation,
        type ColorParser
    } from './AnnotationCanvas.helpers';
    import { AnnotationCanvasRenderer, createCanvasId } from './AnnotationCanvas.renderer';

    interface Props {
        sampleId: string;
        sourceWidth: number;
        sourceHeight: number;
        outputWidth?: number;
        outputHeight?: number;
        objectFit?: 'contain' | 'cover';
        sourceCrop?: SourceCrop;
        annotations?: AnnotationCanvasAnnotation[];
        alpha?: number;
        className?: string;
    }

    const {
        sampleId,
        sourceWidth,
        sourceHeight,
        outputWidth,
        outputHeight,
        objectFit = 'contain',
        sourceCrop,
        annotations = [],
        alpha = 0.4,
        className = ''
    }: Props = $props();

    const canvasWidth = $derived(Math.max(1, Math.round(outputWidth ?? sourceWidth)));
    const canvasHeight = $derived(Math.max(1, Math.round(outputHeight ?? sourceHeight)));

    const { customLabelColorsStore } = useCustomLabelColors();
    const { customSourceColorsStore } = useCustomSourceColors();

    let canvasEl: HTMLCanvasElement | null = null;
    let parseColor: ColorParser = () => [0, 0, 0, 0];
    // Captured once, so the worker keeps the same ID even if sampleId changes later.
    const renderer = new AnnotationCanvasRenderer(
        createCanvasId(untrack(() => sampleId)),
        () => canvasEl
    );

    onMount(() => {
        parseColor = createColorParser();
    });

    onDestroy(() => {
        renderer.dispose();
    });

    $effect(() => {
        const payload = buildRenderPayload({
            annotations,
            alpha,
            customColorMaps: { label: $customLabelColorsStore, source: $customSourceColorsStore },
            parseColor
        });
        renderer.render(payload, {
            sourceWidth,
            sourceHeight,
            outputWidth: canvasWidth,
            outputHeight: canvasHeight,
            objectFit,
            sourceCrop: sourceCrop ? { ...sourceCrop } : undefined
        });
    });
</script>

<canvas bind:this={canvasEl} class={className}></canvas>

<style>
    canvas {
        display: block;
    }
</style>
