import {
    acquireMaskRendererWorker,
    releaseMaskRendererWorker
} from '#lib/workers/maskRendererPool.ts';
import {
    drawBoxesOnContext,
    drawPolygonsOnContext,
    getVisibleCanvasRect,
    transformBoxes,
    transformPolygons,
    type CanvasRect,
    type PolygonInput,
    type RenderGeometry
} from '#lib/workers/maskRendererUtils.ts';
import type { BoxPayload, RenderPayload } from './AnnotationCanvas.helpers';

interface ContextOptions {
    willReadFrequently?: boolean;
}

interface WorkerImageMessage {
    canvasId: string;
    width: number;
    height: number;
    data: Uint8ClampedArray;
    boxes?: BoxPayload[];
    polygons?: PolygonInput[];
    polygonClipRect: CanvasRect;
    stroke?: number;
}

let canvasInstanceCounter = 0;

/** Gives a canvas ID that is unique even when two canvases show the same sample. */
export const createCanvasId = (sampleId: string): string => `${sampleId}-${createInstanceSuffix()}`;

/**
 * Draws annotations on one canvas. Boxes and polygons alone are drawn on the main thread. Masks
 * are drawn by a shared worker, into an OffscreenCanvas when the browser allows the transfer.
 */
export class AnnotationCanvasRenderer {
    private readonly canvasId: string;
    private readonly getCanvas: () => HTMLCanvasElement | null;
    private worker: Worker | null = null;
    private hasOffscreen = false;
    private hasMainThreadContext = false;

    // Shared workers multiplex multiple canvases, so every message carries `canvasId`.
    constructor(canvasId: string, getCanvas: () => HTMLCanvasElement | null) {
        this.canvasId = canvasId;
        this.getCanvas = getCanvas;
    }

    render(payload: RenderPayload, geometry: RenderGeometry): void {
        this.syncCanvasBackingSize(geometry);
        if (!this.worker && payload.masks.length === 0) {
            this.renderOnMainThread(payload, geometry);
            return;
        }
        this.renderInWorker(payload, geometry);
    }

    dispose(): void {
        if (!this.worker) {
            return;
        }
        this.worker.postMessage({ type: 'dispose', canvasId: this.canvasId });
        this.worker.removeEventListener('message', this.handleWorkerMessage);
        releaseMaskRendererWorker(this.worker);
        this.worker = null;
    }

    private syncCanvasBackingSize(geometry: RenderGeometry): void {
        // The HTML canvas owns its backing size only until it is transferred. After transfer,
        // resizing it throws; subsequent OffscreenCanvas sizing happens in the worker.
        const canvas = this.getCanvas();
        if (!canvas || this.hasOffscreen) {
            return;
        }
        canvas.width = geometry.outputWidth;
        canvas.height = geometry.outputHeight;
    }

    private renderOnMainThread(payload: RenderPayload, geometry: RenderGeometry): void {
        const ctx = this.getMainThreadContext({ willReadFrequently: true });
        if (!ctx) {
            return;
        }

        ctx.clearRect(0, 0, geometry.outputWidth, geometry.outputHeight);
        if (!payload.boxes.length && !payload.polygons.length) {
            return;
        }

        const polygons = transformPolygons(geometry, payload.polygons);
        drawPolygonsOnContext(ctx, polygons, getVisibleCanvasRect(geometry));
        drawBoxesOnContext(ctx, transformBoxes(geometry, payload.boxes));
    }

    private renderInWorker(payload: RenderPayload, geometry: RenderGeometry): void {
        if (!this.worker) {
            this.setupWorker();
        }
        const worker = this.worker;
        if (!worker) {
            return;
        }

        // Clear fallback canvas path to avoid stale pixels before new draw arrives.
        if (!this.hasOffscreen) {
            this.getMainThreadContext()?.clearRect(
                0,
                0,
                geometry.outputWidth,
                geometry.outputHeight
            );
        }

        worker.postMessage({
            type: 'render',
            canvasId: this.canvasId,
            ...geometry,
            ...payload
        });
    }

    private setupWorker(): void {
        const canvas = this.getCanvas();
        if (!canvas) {
            return;
        }

        const worker = acquireMaskRendererWorker();
        worker.addEventListener('message', this.handleWorkerMessage);
        this.worker = worker;

        if (!canvas.transferControlToOffscreen || this.hasMainThreadContext) {
            return;
        }
        try {
            // Preferred path: worker draws directly into the canvas through OffscreenCanvas.
            const offscreen = canvas.transferControlToOffscreen();
            worker.postMessage({ type: 'init', canvasId: this.canvasId, canvas: offscreen }, [
                offscreen
            ]);
            this.hasOffscreen = true;
        } catch {
            // A browser may reject transfer if any code acquired a context first. Keep the
            // canvas main-thread-owned and use worker-produced pixel buffers in that case.
            this.hasOffscreen = false;
        }
    }

    private readonly handleWorkerMessage = (event: MessageEvent): void => {
        // Ignore frames produced for other canvases that share the same worker instance.
        if (event.data?.type !== 'image' || event.data?.canvasId !== this.canvasId) {
            return;
        }

        const ctx = this.getMainThreadContext({ willReadFrequently: true });
        if (!ctx) {
            return;
        }

        const {
            width,
            height,
            data,
            boxes = [],
            polygons = [],
            polygonClipRect,
            stroke = 2
        } = event.data as WorkerImageMessage;

        // Worker transfers pixel buffer ownership; clone into a fresh Uint8ClampedArray for ImageData.
        ctx.putImageData(new ImageData(new Uint8ClampedArray(data), width, height), 0, 0);
        drawPolygonsOnContext(ctx, polygons, polygonClipRect, stroke);
        drawBoxesOnContext(ctx, boxes, stroke);
    };

    private getMainThreadContext(options?: ContextOptions): CanvasRenderingContext2D | null {
        const canvas = this.getCanvas();
        if (!canvas || this.hasOffscreen) {
            return null;
        }

        const context = canvas.getContext('2d', options) as CanvasRenderingContext2D | null;
        if (context) {
            this.hasMainThreadContext = true;
        }
        return context;
    }
}

const createInstanceSuffix = (): string => {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
        return crypto.randomUUID();
    }

    const fallbackSuffix = canvasInstanceCounter;
    canvasInstanceCounter += 1;
    return String(fallbackSuffix);
};
