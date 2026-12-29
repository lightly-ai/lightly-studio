import { render } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { usePixelCanvases } from '#lib/testing/mockPixelCanvas.testHelpers.ts';
import SampleAnnotationSegmentationRLE from './SampleAnnotationSegmentationRLE.svelte';

const CANVAS_DATA_URL = 'data:image/png;base64,canvas';
// 4 pixels wide and 3 pixels high: 5 background, 2 mask and 5 background pixels.
const defaultProps = { width: 4, segmentation: [5, 2, 5] };

describe('SampleAnnotationSegmentationRLE', () => {
    beforeEach(() => {
        usePixelCanvases();
        vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue(CANVAS_DATA_URL);
    });
    afterEach(() => vi.restoreAllMocks());

    it('draws the mask over the full image, with the height from the run lengths', () => {
        const { container } = render(SampleAnnotationSegmentationRLE, { props: defaultProps });

        const image = container.querySelector('image');
        expect(image).toHaveAttribute('href', CANVAS_DATA_URL);
        expect(image).toHaveAttribute('width', '4');
        expect(image).toHaveAttribute('height', '3');
    });

    it('shows the prerendered mask when there is one', () => {
        const prerenderedDataUrl = 'data:image/png;base64,prerendered';
        const { container } = render(SampleAnnotationSegmentationRLE, {
            props: { ...defaultProps, prerenderedDataUrl, prerenderedHeight: 3 }
        });

        expect(container.querySelector('image')).toHaveAttribute('href', prerenderedDataUrl);
    });

    it('rejects a mask without run lengths', () => {
        const segmentation = undefined as unknown as number[];

        expect(() =>
            render(SampleAnnotationSegmentationRLE, { props: { ...defaultProps, segmentation } })
        ).toThrow('Segmentation data is required');
    });
});
