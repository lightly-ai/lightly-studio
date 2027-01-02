import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { renderCropObjectUrl, type CropWindow } from './renderCropObjectUrl';

class MockImage {
    static latest: MockImage;
    onload: (() => void) | null = null;
    onerror: (() => void) | null = null;
    // Half the size of the sample in `cropWindow`.
    naturalWidth = 500;
    naturalHeight = 400;
    crossOrigin = '';
    src = '';
    constructor() {
        MockImage.latest = this;
    }
}

const cropWindow: CropWindow = {
    sourceUrl: '/thumbnail.jpg',
    sampleWidth: 1000,
    sampleHeight: 800,
    windowWidth: 200,
    windowHeight: 100,
    windowX: 80,
    windowY: 60
};

describe('renderCropObjectUrl', () => {
    const context = { fillStyle: '', fillRect: vi.fn(), drawImage: vi.fn() };
    const createObjectURL = vi.fn(() => 'blob:crop');
    const blob = new Blob(['png']);
    let getContext: ReturnType<typeof vi.spyOn>;
    let toBlob: ReturnType<typeof vi.spyOn>;

    beforeEach(() => {
        vi.stubGlobal('Image', MockImage);
        // jsdom does not implement object URLs.
        vi.stubGlobal('URL', Object.assign(class extends URL {}, { createObjectURL }));
        getContext = vi
            .spyOn(HTMLCanvasElement.prototype, 'getContext')
            .mockReturnValue(context as unknown as GPUCanvasContext);
        toBlob = vi
            .spyOn(HTMLCanvasElement.prototype, 'toBlob')
            .mockImplementation((callback) => callback(blob));
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
        vi.clearAllMocks();
    });

    it('draws the crop window at the resolution of the thumbnail', async () => {
        const result = renderCropObjectUrl(cropWindow, { cancelled: false });
        const image = MockImage.latest;
        expect(image.src).toBe('/thumbnail.jpg');
        expect(image.crossOrigin).toBe('anonymous');
        image.onload?.();

        await expect(result).resolves.toBe('blob:crop');
        const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement;
        expect([canvas.width, canvas.height]).toEqual([100, 50]);
        expect(context.drawImage).toHaveBeenCalledWith(image, -40, -30, 500, 400);
        expect(createObjectURL).toHaveBeenCalledWith(blob);
    });

    it('keeps the canvas at least one pixel large', async () => {
        const result = renderCropObjectUrl(
            { ...cropWindow, windowWidth: 0.1, windowHeight: 0.1 },
            { cancelled: false }
        );
        MockImage.latest.onload?.();

        await result;
        const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement;
        expect([canvas.width, canvas.height]).toEqual([1, 1]);
    });

    it('resolves to null when cancelled before the image loads', async () => {
        const token = { cancelled: false };
        const result = renderCropObjectUrl(cropWindow, token);
        token.cancelled = true;
        MockImage.latest.onload?.();

        await expect(result).resolves.toBeNull();
        expect(context.drawImage).not.toHaveBeenCalled();
    });

    it('creates no object URL when cancelled during encoding', async () => {
        const token = { cancelled: false };
        toBlob.mockImplementation((callback: BlobCallback) => {
            token.cancelled = true;
            callback(blob);
        });
        const result = renderCropObjectUrl(cropWindow, token);
        MockImage.latest.onload?.();

        await expect(result).resolves.toBeNull();
        expect(createObjectURL).not.toHaveBeenCalled();
    });

    it('resolves to null when the image fails to load', async () => {
        const result = renderCropObjectUrl(cropWindow, { cancelled: false });
        MockImage.latest.onerror?.();

        await expect(result).resolves.toBeNull();
    });

    it('resolves to null when the canvas has no 2D context', async () => {
        getContext.mockReturnValue(null);
        const result = renderCropObjectUrl(cropWindow, { cancelled: false });
        MockImage.latest.onload?.();

        await expect(result).resolves.toBeNull();
    });
});
