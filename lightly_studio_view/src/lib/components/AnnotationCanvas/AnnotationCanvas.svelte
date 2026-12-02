<script module lang="ts">
    let annotationCanvasInstanceCounter = 0;

    const createCanvasInstanceSuffix = (): string => {
        if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
            return crypto.randomUUID();
        }

        const fallbackSuffix = annotationCanvasInstanceCounter;
        annotationCanvasInstanceCounter += 1;
        return String(fallbackSuffix);
    };
</script>

<script lang="ts">
    // TODO(Michal, 12/2026): Move the render logic to a plain TypeScript file. This file is
    // over the size limit for components.
    import { onDestroy, onMount, untrack } from 'svelte';
    import { useCustomLabelColors } from '$lib/hooks/useCustomLabelColors';
    import { useCustomSourceColors } from '$lib/hooks';
    import {
        acquireMaskRendererWorker,
        releaseMaskRendererWorker
    } from '$lib/workers/maskRendererPool';
    import {
        drawBoxesOnContext,
        drawPolygonsOnContext,
        getVisibleCanvasRect,
        transformBoxes,
        transformPolygons,
        type CanvasRect,
        type PolygonInput,
        type RenderGeometry,
        type SourceCrop
    } from '$lib/workers/maskRendererUtils';
    import {
        buildRenderPayload,
        createColorParser,
        type AnnotationCanvasAnnotation,
        type BoxPayload,
        type ColorParser,
        type CustomColorMaps,
        type RenderPayload
    } from './AnnotationCanvas.helpers';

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
    let worker: Worker | null = null;
    let workerReady = false;
    let hasOffscreen = false;
    let hasMainThreadContext = false;
    // Shared workers multiplex multiple canvases. Captured once — never re-derived — so that
    // setupWorker(), render(), handleWorkerMessage(), and onDestroy() all reference the same ID
    // even if sampleId changes after the worker has been initialised.
    const canvasId = `${untrack(() => sampleId)}-${createCanvasInstanceSuffix()}`;

    let parseColor: ColorParser = () => [0, 0, 0, 0];

    interface ContextOptions {
        willReadFrequently?: boolean;
    }

    const getMainThreadContext = (options?: ContextOptions): CanvasRenderingContext2D | null => {
        if (!canvasEl || hasOffscreen) {
            return null;
        }

        const context = canvasEl.getContext('2d', options) as CanvasRenderingContext2D | null;
        if (context) {
            hasMainThreadContext = true;
        }
        return context;
    };

    const render = (
        customColorMaps: CustomColorMaps = {
            label: $customLabelColorsStore,
            source: $customSourceColorsStore
        }
    ) => {
        const payload = buildRenderPayload({ annotations, alpha, customColorMaps, parseColor });
        const geometry: RenderGeometry = {
            sourceWidth,
            sourceHeight,
            outputWidth: canvasWidth,
            outputHeight: canvasHeight,
            objectFit,
            sourceCrop: sourceCrop ? { ...sourceCrop } : undefined
        };

        syncCanvasBackingSize();
        if (!workerReady && payload.masks.length === 0) {
            renderOnMainThread(payload, geometry);
            return;
        }
        renderInWorker(payload, geometry);
    };

    const syncCanvasBackingSize = () => {
        // The HTML canvas owns its backing size only until it is transferred. After transfer,
        // resizing it throws; subsequent OffscreenCanvas sizing happens in the worker.
        if (!canvasEl || hasOffscreen) {
            return;
        }
        canvasEl.width = canvasWidth;
        canvasEl.height = canvasHeight;
    };

    const renderOnMainThread = (payload: RenderPayload, geometry: RenderGeometry) => {
        if (!canvasEl) {
            return;
        }

        const ctx = getMainThreadContext({ willReadFrequently: true });
        if (!ctx) {
            return;
        }

        ctx.clearRect(0, 0, canvasWidth, canvasHeight);
        if (!payload.boxes.length && !payload.polygons.length) {
            return;
        }

        const polygons = transformPolygons(geometry, payload.polygons);
        drawPolygonsOnContext(ctx, polygons, getVisibleCanvasRect(geometry));
        drawBoxesOnContext(ctx, transformBoxes(geometry, payload.boxes));
    };

    const renderInWorker = (payload: RenderPayload, geometry: RenderGeometry) => {
        if (!workerReady) {
            setupWorker();
        }

        if (!worker || !workerReady) {
            return;
        }

        // Clear fallback canvas path to avoid stale pixels before new draw arrives.
        if (!hasOffscreen && canvasEl) {
            const ctx = getMainThreadContext();
            ctx?.clearRect(0, 0, canvasWidth, canvasHeight);
        }

        worker.postMessage({
            type: 'render',
            canvasId,
            ...geometry,
            ...payload
        });
    };

    const handleWorkerMessage = (event: MessageEvent) => {
        // Ignore frames produced for other canvases that share the same worker instance.
        if (event.data?.type !== 'image' || event.data?.canvasId !== canvasId || !canvasEl) {
            return;
        }

        const {
            width: w,
            height: h,
            data,
            boxes = [],
            polygons = [],
            polygonClipRect,
            stroke = 2
        } = event.data as {
            canvasId: string;
            width: number;
            height: number;
            data: Uint8ClampedArray;
            boxes?: BoxPayload[];
            polygons?: PolygonInput[];
            polygonClipRect: CanvasRect;
            stroke?: number;
        };

        const ctx = getMainThreadContext({ willReadFrequently: true });
        if (!ctx) {
            return;
        }

        // Worker transfers pixel buffer ownership; clone into a fresh Uint8ClampedArray for ImageData.
        const imageData = new ImageData(new Uint8ClampedArray(data), w, h);
        ctx.putImageData(imageData, 0, 0);

        drawPolygonsOnContext(ctx, polygons, polygonClipRect, stroke);
        drawBoxesOnContext(ctx, boxes, stroke);
    };

    const setupWorker = () => {
        if (!canvasEl || worker) {
            return;
        }

        worker = acquireMaskRendererWorker();
        worker.addEventListener('message', handleWorkerMessage);

        if (canvasEl.transferControlToOffscreen && !hasMainThreadContext) {
            try {
                // Preferred path: worker draws directly into the canvas through OffscreenCanvas.
                const offscreen = canvasEl.transferControlToOffscreen();
                worker.postMessage({ type: 'init', canvasId, canvas: offscreen }, [offscreen]);
                hasOffscreen = true;
            } catch {
                // A browser may reject transfer if any code acquired a context first. Keep the
                // canvas main-thread-owned and use worker-produced pixel buffers in that case.
                hasOffscreen = false;
            }
        }

        workerReady = true;
    };

    onMount(() => {
        parseColor = createColorParser();
    });

    onDestroy(() => {
        if (worker) {
            worker.postMessage({ type: 'dispose', canvasId });
            worker.removeEventListener('message', handleWorkerMessage);
            releaseMaskRendererWorker(worker);
            worker = null;
        }
    });

    $effect(() => {
        render({ label: $customLabelColorsStore, source: $customSourceColorsStore });
    });
</script>

<canvas bind:this={canvasEl} class={className}></canvas>

<style>
    canvas {
        display: block;
    }
</style>
