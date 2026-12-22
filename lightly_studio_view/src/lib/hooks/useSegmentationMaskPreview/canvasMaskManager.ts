interface CanvasMaskManager {
    ensureCanvasMaskContext: (width: number, height: number) => CanvasRenderingContext2D | null;
    drawMaskToCanvas: (mask: Uint8Array | null, width: number, height: number) => void;
    ensureStrokeMaskContext: (width: number, height: number) => CanvasRenderingContext2D | null;
    toBinaryMaskFromCanvas: (width: number, height: number) => Uint8Array | null;
    toStrokeMaskFromCanvas: (width: number, height: number) => Uint8Array | null;
    getCanvasMaskCanvas: () => HTMLCanvasElement | null;
    destroy: () => void;
}

export function createCanvasMaskManager(): CanvasMaskManager {
    let canvasMaskCanvas: HTMLCanvasElement | null = null;
    let canvasMaskContext: CanvasRenderingContext2D | null = null;

    // Holds the full footprint painted since the last drawMaskToCanvas, also over the base mask.
    let strokeCanvas: HTMLCanvasElement | null = null;
    let strokeContext: CanvasRenderingContext2D | null = null;

    const ensureCanvasMaskContext = (width: number, height: number) => {
        if (typeof document === 'undefined') return null;

        if (
            !canvasMaskCanvas ||
            canvasMaskCanvas.width !== width ||
            canvasMaskCanvas.height !== height
        ) {
            // Recreate when image size changes.
            canvasMaskCanvas = document.createElement('canvas');
            canvasMaskCanvas.width = width;
            canvasMaskCanvas.height = height;
            canvasMaskContext = null;
        }

        if (canvasMaskContext) return canvasMaskContext;

        canvasMaskContext = canvasMaskCanvas.getContext('2d');
        return canvasMaskContext;
    };

    const ensureStrokeMaskContext = (width: number, height: number) => {
        if (typeof document === 'undefined') return null;

        if (!strokeCanvas || strokeCanvas.width !== width || strokeCanvas.height !== height) {
            strokeCanvas = document.createElement('canvas');
            strokeCanvas.width = width;
            strokeCanvas.height = height;
            strokeContext = null;
        }

        if (strokeContext) return strokeContext;

        strokeContext = strokeCanvas.getContext('2d');
        return strokeContext;
    };

    const drawMaskToCanvas = (mask: Uint8Array | null, width: number, height: number) => {
        const canvasContext = ensureCanvasMaskContext(width, height);
        if (!canvasContext || !canvasMaskCanvas) return;

        canvasContext.clearRect(0, 0, canvasMaskCanvas.width, canvasMaskCanvas.height);
        ensureStrokeMaskContext(width, height)?.clearRect(0, 0, width, height);
        if (!mask) return;

        // Encode binary mask as alpha-only pixels.
        const imageData = canvasContext.createImageData(width, height);
        const pixels = imageData.data;

        for (let i = 0; i < mask.length; i++) {
            if (mask[i] !== 1) continue;
            pixels[i * 4 + 3] = 255; // +3 selects alpha in RGBA.
        }

        canvasContext.putImageData(imageData, 0, 0);
    };

    const toBinaryMaskFromCanvas = (width: number, height: number) =>
        readBinaryMask(ensureCanvasMaskContext(width, height), canvasMaskCanvas);

    const toStrokeMaskFromCanvas = (width: number, height: number) =>
        readBinaryMask(ensureStrokeMaskContext(width, height), strokeCanvas);

    const getCanvasMaskCanvas = () => canvasMaskCanvas;

    const destroy = () => {
        canvasMaskCanvas = null;
        canvasMaskContext = null;
        strokeCanvas = null;
        strokeContext = null;
    };

    return {
        ensureCanvasMaskContext,
        ensureStrokeMaskContext,
        drawMaskToCanvas,
        toBinaryMaskFromCanvas,
        toStrokeMaskFromCanvas,
        getCanvasMaskCanvas,
        destroy
    };
}

function readBinaryMask(
    context: CanvasRenderingContext2D | null,
    canvas: HTMLCanvasElement | null
): Uint8Array | null {
    if (!context || !canvas) return null;

    const imageData = context.getImageData(0, 0, canvas.width, canvas.height);
    const binaryMask = new Uint8Array(canvas.width * canvas.height);
    const pixels = imageData.data;

    // Any non-zero alpha is a foreground mask pixel.
    for (let i = 0; i < binaryMask.length; i++) {
        binaryMask[i] = pixels[i * 4 + 3] > 0 ? 1 : 0;
    }

    return binaryMask;
}
