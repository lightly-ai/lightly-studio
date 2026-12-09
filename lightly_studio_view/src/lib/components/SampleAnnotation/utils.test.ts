import { vi, beforeEach, afterEach } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import {
    computeBoundingBoxFromMask,
    getAnnotationColors,
    getBoundingBox,
    encodeBinaryMaskToRLE,
    decodeRLEToBinaryMask,
    maskToDataUrl,
    interpolateLineBetweenPoints,
    polygonsToSvgPath,
    rleToSvgPath
} from '$lib/components/SampleAnnotation/utils';
import { getColorByLabel, getColorBySource, withAlpha } from '$lib/utils';

describe('SampleAnnotationUtils', () => {
    it('returns the rounded box of a polygon annotation', () => {
        const annotation = {
            annotation_type: 'polygon',
            polygon_details: {
                x: 1.4,
                y: 2.6,
                width: 10.2,
                height: 20.5,
                polygons: [
                    [
                        [1.4, 2.6],
                        [11.6, 2.6],
                        [11.6, 23.1]
                    ]
                ]
            }
        } as AnnotationView;

        expect(getBoundingBox(annotation)).toEqual({ x: 1, y: 3, width: 10, height: 21 });
    });

    it('returns a 1x1 bounding box for a single active pixel', () => {
        const width = 4;
        const height = 3;

        // Pixel at (2, 1)
        const mask = new Uint8Array([0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0]);

        const bbox = computeBoundingBoxFromMask(mask, width, height);

        expect(bbox).toEqual({
            x: 2,
            y: 1,
            width: 1,
            height: 1
        });
    });

    it('encodes an empty mask', () => {
        // Empty masks must return [0] to ensure a valid, decodable RLE
        const mask = new Uint8Array([]);

        const rle = encodeBinaryMaskToRLE(mask);

        expect(rle).toEqual([0]);
    });

    it('encodes a segmentation mask', () => {
        // Binary mask represented 1D array
        // Values: 0 = background, 1 = foreground
        const mask = new Uint8Array([0, 0, 0, 1, 1, 1, 1, 1, 0, 0, 1]);

        const rle = encodeBinaryMaskToRLE(mask);

        // Mask runs:
        //  3 zeros -> [0, 0, 0]
        //  5 ones  -> [1, 1, 1, 1, 1]
        //  2 zeros -> [0, 0]
        //  1 one   -> [1]
        expect(rle).toEqual([3, 5, 2, 1]);
    });

    it('decodes a RLE mask', () => {
        // Total pixels = width * height = 3 * 2 = 6
        const mask = decodeRLEToBinaryMask([2, 3, 1], 3, 2);

        // [2, 3, 1] means:
        //  2 zeros -> [0, 0]
        //  3 ones  -> [1, 1, 1]
        //  1 zero  -> [0]
        expect(mask).toEqual(new Uint8Array([0, 0, 1, 1, 1, 0]));
    });

    it('converts an RLE mask to a path that covers only the mask pixels', () => {
        // 4px wide: row 0 = 0011, row 1 = 1100, row 2 = 0100.
        const path = rleToSvgPath([2, 4, 3, 1], 4);

        expect(path).toBe('M2 0h2v1h-2zM0 1h2v1h-2zM1 2h1v1h-1z');
    });

    it('converts each polygon part into a closed subpath', () => {
        expect(
            polygonsToSvgPath([
                [
                    [1, 2],
                    [11, 2],
                    [11, 14]
                ],
                [
                    [20, 20],
                    [30, 20],
                    [30, 30]
                ]
            ])
        ).toBe('M1 2L11 2L11 14ZM20 20L30 20L30 30Z');
    });

    it('skips parts with fewer than three vertices', () => {
        expect(
            polygonsToSvgPath([
                [
                    [1, 2],
                    [3, 4]
                ]
            ])
        ).toBe('');
    });

    it('writes parts of opposite winding in the same direction', () => {
        expect(
            polygonsToSvgPath([
                [
                    [0, 0],
                    [4, 0],
                    [4, 4],
                    [0, 4]
                ],
                [
                    [2, 2],
                    [2, 6],
                    [6, 6],
                    [6, 2]
                ]
            ])
        ).toBe('M0 0L4 0L4 4L0 4ZM6 2L6 6L2 6L2 2Z');
    });

    it('interpolates points along a line', () => {
        const from = { x: 0, y: 0 };
        const to = { x: 3, y: 4 };

        const points = interpolateLineBetweenPoints(from, to);

        expect(points).toHaveLength(10);
        expect(points[0]).toEqual({ x: 0.3, y: 0.4 });
        expect(points[points.length - 1]).toEqual(to);
    });

    describe('maskToDataUrl', () => {
        let mockCtx: {
            createImageData: ReturnType<typeof vi.fn>;
            putImageData: ReturnType<typeof vi.fn>;
        };
        let mockCanvas: {
            width: number;
            height: number;
            getContext: ReturnType<typeof vi.fn>;
            toDataURL: ReturnType<typeof vi.fn>;
        };
        let capturedImageData: { data: Uint8ClampedArray } | null = null;

        beforeEach(() => {
            capturedImageData = null;
            mockCtx = {
                createImageData: vi.fn((width: number, height: number) => ({
                    width,
                    height,
                    data: new Uint8ClampedArray(width * height * 4)
                })),
                putImageData: vi.fn((imageData: { data: Uint8ClampedArray }) => {
                    capturedImageData = imageData;
                })
            };
            mockCanvas = {
                width: 0,
                height: 0,
                getContext: vi.fn(() => mockCtx),
                toDataURL: vi.fn().mockReturnValue('data:image/png;base64,mockDataUrl')
            };

            vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
                if (tagName === 'canvas') {
                    return mockCanvas as unknown as HTMLCanvasElement;
                }
                throw new Error(`Unexpected createElement call: ${tagName}`);
            });
        });

        afterEach(() => {
            vi.restoreAllMocks();
        });

        it('converts a mask to a data URL', () => {
            const mask = new Uint8Array([0, 1, 1, 0]);
            const color = { r: 255, g: 0, b: 0, a: 128 };

            const dataUrl = maskToDataUrl(mask, 2, 2, color);

            expect(dataUrl).toEqual('data:image/png;base64,mockDataUrl');
            expect(mockCanvas.width).toEqual(2);
            expect(mockCanvas.height).toEqual(2);
            expect(mockCtx.createImageData).toHaveBeenCalledWith(2, 2);
            expect(mockCtx.putImageData).toHaveBeenCalledTimes(1);
            expect(mockCanvas.toDataURL).toHaveBeenCalledTimes(1);
        });

        it('sets correct pixel colors in image data', () => {
            const mask = new Uint8Array([0, 1, 1, 0]);
            const color = { r: 255, g: 0, b: 0, a: 128 };

            maskToDataUrl(mask, 2, 2, color);

            expect(capturedImageData).not.toBeNull();
            if (!capturedImageData) return;

            const data = capturedImageData.data;
            // Pixel 0: mask=0, should be transparent (all zeros)
            expect(data.slice(0, 4)).toEqual(new Uint8ClampedArray([0, 0, 0, 0]));
            // Pixel 1: mask=1, should be red with alpha 128
            expect(data.slice(4, 8)).toEqual(new Uint8ClampedArray([255, 0, 0, 128]));
            // Pixel 2: mask=1, should be red with alpha 128
            expect(data.slice(8, 12)).toEqual(new Uint8ClampedArray([255, 0, 0, 128]));
            // Pixel 3: mask=0, should be transparent
            expect(data.slice(12, 16)).toEqual(new Uint8ClampedArray([0, 0, 0, 0]));
        });
    });
});

describe('getAnnotationColors', () => {
    const annotation = {
        annotation_label: { annotation_label_name: 'car' },
        annotation_collection_id: 'collection-1'
    } as AnnotationView;
    const settings = {
        colorBySource: false,
        collectionIdToName: { 'collection-1': 'predictions' },
        customLabelColors: {},
        customSourceColors: {},
        highlight: 'auto' as const
    };

    it('colors by class', () => {
        expect(getAnnotationColors(annotation, settings)).toEqual({
            colorText: getColorByLabel('car', 1),
            colorStroke: getColorByLabel('car', 1).color,
            colorFill: getColorByLabel('car', 0.4).color,
            customAlpha: undefined
        });
    });

    it('colors by source', () => {
        const colors = getAnnotationColors(annotation, { ...settings, colorBySource: true });

        expect(colors.colorStroke).toBe(getColorBySource('predictions', 1).color);
        expect(colors.colorFill).toBe(getColorBySource('predictions', 0.4).color);
    });

    it('prefers the custom color of the class', () => {
        const customLabelColors = { car: { color: '#ff0000', alpha: 0.5 } };

        const colors = getAnnotationColors(annotation, { ...settings, customLabelColors });

        expect(colors.colorStroke).toBe('#ff0000');
        expect(colors.colorFill).toBe('#ff0000');
        expect(colors.customAlpha).toBe(0.5);
    });

    it('dims a disabled annotation and clears the fill of an active one', () => {
        const disabled = getAnnotationColors(annotation, { ...settings, highlight: 'disabled' });
        const active = getAnnotationColors(annotation, { ...settings, highlight: 'active' });

        expect(disabled.colorStroke).toBe(withAlpha(getColorByLabel('car', 1).color, 0.1));
        expect(disabled.colorFill).toBe(withAlpha(getColorByLabel('car', 0.4).color, 0.1));
        expect(active.colorStroke).toBe(getColorByLabel('car', 1).color);
        expect(active.colorFill).toBe(withAlpha(getColorByLabel('car', 0.4).color, 0));
    });
});
