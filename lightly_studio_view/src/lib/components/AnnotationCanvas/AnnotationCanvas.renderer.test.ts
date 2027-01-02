import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { RenderGeometry } from '#lib/workers/maskRendererUtils.ts';
import type { RenderPayload } from './AnnotationCanvas.helpers';
import { AnnotationCanvasRenderer, createCanvasId } from './AnnotationCanvas.renderer';

const { acquireMaskRendererWorker, releaseMaskRendererWorker } = vi.hoisted(() => ({
    acquireMaskRendererWorker: vi.fn(),
    releaseMaskRendererWorker: vi.fn()
}));

vi.mock('#lib/workers/maskRendererPool.ts', () => ({
    acquireMaskRendererWorker,
    releaseMaskRendererWorker
}));

const geometry: RenderGeometry = {
    sourceWidth: 2,
    sourceHeight: 1,
    outputWidth: 2,
    outputHeight: 1,
    objectFit: 'contain'
};

const emptyPayload: RenderPayload = { masks: [], boxes: [], polygons: [] };

const maskPayload: RenderPayload = {
    ...emptyPayload,
    masks: [{ rle: [0, 2], color: [255, 0, 0, 255] }]
};

const workerImage = {
    type: 'image',
    canvasId: 'canvas-1',
    width: 2,
    height: 1,
    data: new Uint8ClampedArray(8),
    polygonClipRect: { x: 0, y: 0, width: 2, height: 1 }
};

class MockWorker extends EventTarget {
    postMessage = vi.fn();

    sendImage(overrides: Partial<typeof workerImage> = {}) {
        this.dispatchEvent(new MessageEvent('message', { data: { ...workerImage, ...overrides } }));
    }
}

describe('createCanvasId', () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it.each([
        ['with', crypto],
        ['without', undefined]
    ])('gives two canvases of one sample different IDs %s crypto support', (_, cryptoApi) => {
        vi.stubGlobal('crypto', cryptoApi);

        const firstId = createCanvasId('sample-1');

        expect(firstId).toMatch(/^sample-1-/);
        expect(createCanvasId('sample-1')).not.toBe(firstId);
    });
});

describe('AnnotationCanvasRenderer', () => {
    const context = { clearRect: vi.fn(), putImageData: vi.fn() };
    let worker: MockWorker;
    let canvas: HTMLCanvasElement | null;
    let renderer: AnnotationCanvasRenderer;

    beforeEach(() => {
        vi.clearAllMocks();
        vi.stubGlobal('ImageData', class {});
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(
            context as unknown as GPUCanvasContext
        );
        worker = new MockWorker();
        acquireMaskRendererWorker.mockReturnValue(worker);
        canvas = document.createElement('canvas');
        renderer = new AnnotationCanvasRenderer('canvas-1', () => canvas);
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
    });

    it('does nothing before the canvas is mounted', () => {
        canvas = null;

        renderer.render(emptyPayload, geometry);
        renderer.render(maskPayload, geometry);

        expect(context.clearRect).not.toHaveBeenCalled();
        expect(acquireMaskRendererWorker).not.toHaveBeenCalled();
    });

    it('paints only the worker images of its own canvas', () => {
        renderer.render(maskPayload, geometry);

        worker.sendImage({ canvasId: 'canvas-2' });
        expect(context.putImageData).not.toHaveBeenCalled();

        worker.sendImage();
        expect(context.putImageData).toHaveBeenCalledOnce();
    });

    it('drops a worker image that arrives after the canvas is unmounted', () => {
        renderer.render(maskPayload, geometry);
        canvas = null;

        worker.sendImage();

        expect(context.putImageData).not.toHaveBeenCalled();
    });

    it('releases the worker once and stops painting its images after dispose', () => {
        renderer.render(maskPayload, geometry);

        renderer.dispose();
        renderer.dispose();
        worker.sendImage();

        expect(worker.postMessage).toHaveBeenLastCalledWith({
            type: 'dispose',
            canvasId: 'canvas-1'
        });
        expect(releaseMaskRendererWorker).toHaveBeenCalledExactlyOnceWith(worker);
        expect(context.putImageData).not.toHaveBeenCalled();
    });
});
