import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import parseColor from './parseColor';

const OPAQUE_BLACK = { r: 0, g: 0, b: 0, a: 255 };

describe('parseColor', () => {
    const context = { fillStyle: '', fillRect: vi.fn(), getImageData: vi.fn() };
    let getContext: ReturnType<typeof vi.spyOn>;

    beforeEach(() => {
        getContext = vi
            .spyOn(HTMLCanvasElement.prototype, 'getContext')
            .mockReturnValue(context as unknown as GPUCanvasContext);
        vi.spyOn(console, 'error').mockImplementation(() => {});
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    it('returns the components of the pixel painted with the color', () => {
        context.getImageData.mockReturnValue({ data: new Uint8ClampedArray([10, 20, 30, 128]) });

        expect(parseColor('rgba(10, 20, 30, 0.5)')).toEqual({ r: 10, g: 20, b: 30, a: 128 });
        expect(context.fillStyle).toBe('rgba(10, 20, 30, 0.5)');
        expect(context.fillRect).toHaveBeenCalledWith(0, 0, 1, 1);
        expect(context.getImageData).toHaveBeenCalledWith(0, 0, 1, 1);
    });

    it('returns opaque black when the canvas has no 2D context', () => {
        getContext.mockReturnValue(null);

        expect(parseColor('red')).toEqual(OPAQUE_BLACK);
    });

    it('returns opaque black when the pixel cannot be read', () => {
        context.getImageData.mockImplementation(() => {
            throw new Error('tainted canvas');
        });

        expect(parseColor('red')).toEqual(OPAQUE_BLACK);
    });
});
