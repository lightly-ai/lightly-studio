import { vi } from 'vitest';

// RGBA layout of canvas image data.
const CHANNELS_PER_PIXEL = 4;
const ALPHA_OFFSET = 3;
const OPAQUE_ALPHA = 255;

// A 2D context that keeps the alpha of each pixel, so a test can read back the saved mask.
const createPixelContext = (canvas: HTMLCanvasElement) => {
    let alpha = new Uint8ClampedArray(canvas.width * canvas.height);
    const context = {
        globalCompositeOperation: 'source-over',
        fillStyle: 'black',
        clearRect: () => {
            alpha = new Uint8ClampedArray(canvas.width * canvas.height);
        },
        createImageData: (width: number, height: number) => ({
            data: new Uint8ClampedArray(width * height * CHANNELS_PER_PIXEL),
            width,
            height
        }),
        putImageData: (imageData: { data: Uint8ClampedArray }) => {
            alpha = alpha.map((_, i) => imageData.data[i * CHANNELS_PER_PIXEL + ALPHA_OFFSET]);
        },
        getImageData: (x: number, y: number, width: number, height: number) => {
            const data = new Uint8ClampedArray(width * height * CHANNELS_PER_PIXEL);
            alpha.forEach((value, i) => {
                data[i * CHANNELS_PER_PIXEL + ALPHA_OFFSET] = value;
            });
            return { data, width, height };
        },
        fillRect: (x: number, y: number, width: number) => {
            const value = context.globalCompositeOperation === 'destination-out' ? 0 : OPAQUE_ALPHA;
            alpha.fill(value, y * canvas.width + x, y * canvas.width + x + width);
        },
        drawImage: vi.fn()
    };
    return context;
};

// Gives each canvas its own pixel context. fillRect ignores the height argument, so it fills one row per call.
export const usePixelCanvases = () => {
    const contexts = new WeakMap<HTMLCanvasElement, ReturnType<typeof createPixelContext>>();
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(function (
        this: HTMLCanvasElement
    ) {
        if (!contexts.has(this)) contexts.set(this, createPixelContext(this));
        return contexts.get(this) as unknown as CanvasRenderingContext2D;
    });
};
