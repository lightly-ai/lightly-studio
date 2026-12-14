import { fireEvent, render } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { usePixelCanvases } from '../mockPixelCanvas';
import SampleEraserRect from './SampleEraserRect.svelte';
import { clickPolygonPoint, drawPolygon } from '../MaskPolygonDrawer/mockPolygonClicks';

const {
    mockAnnotationContext,
    isAnnotationLockedMock,
    finishEraseMock,
    decodeRLEToBinaryMaskMock,
    getImageCoordsMock
} = vi.hoisted(() => {
    const context = { annotationId: null as string | null, isDrawing: false };
    return {
        mockAnnotationContext: context,
        isAnnotationLockedMock: vi.fn<(annotationId?: string | null) => boolean>(() => false),
        finishEraseMock: vi.fn<(mask: Uint8Array) => Promise<void>>(() => Promise.resolve()),
        decodeRLEToBinaryMaskMock: vi.fn(),
        getImageCoordsMock: vi.fn(() => ({ x: 10, y: 12 }))
    };
});

vi.mock('$app/state', () => ({ page: { params: { dataset_id: 'dataset-1' } } }));

vi.mock('$lib/components/SampleAnnotation/utils', () => ({
    decodeRLEToBinaryMask: decodeRLEToBinaryMaskMock,
    getImageCoordsFromMouse: getImageCoordsMock
}));

vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    useAnnotationLabelContext: () => ({
        context: mockAnnotationContext,
        setIsDrawing: (value: boolean) => {
            mockAnnotationContext.isDrawing = value;
        },
        setAnnotationId: vi.fn(),
        isAnnotationLocked: isAnnotationLockedMock
    })
}));

vi.mock('$lib/hooks/useAnnotation/useAnnotation', () => ({
    useAnnotation: () => ({ updateAnnotation: vi.fn() })
}));

vi.mock('$lib/hooks/useAnnotationLabels/useAnnotationLabels', () => ({
    useAnnotationLabels: () => ({ data: [] })
}));

vi.mock('$lib/hooks/useAnnotationCollections/useAnnotationCollections', () => ({
    useAnnotationCollections: () => ({ data: [] })
}));

vi.mock('$lib/hooks/useCreateAnnotation/useCreateAnnotation', () => ({
    useCreateAnnotation: () => ({ createAnnotation: vi.fn() })
}));

vi.mock('$lib/hooks/useDeleteAnnotation/useDeleteAnnotation', () => ({
    useDeleteAnnotation: () => ({ deleteAnnotation: vi.fn() })
}));

vi.mock('$lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation', () => ({
    useAnnotationDeleteNavigation: () => ({})
}));

vi.mock('$lib/hooks/useSegmentationMaskEraser', () => ({
    useSegmentationMaskEraser: () => ({ finishErase: finishEraseMock })
}));

const MASK_SIZE = 20;
const ORIGINAL_PIXEL = 0;
const PRESSED_POINT = { x: 10, y: 12 };
const MOVED_POINT = { x: 15, y: 12 };

const pixelIndex = (point: { x: number; y: number }) => point.y * MASK_SIZE + point.x;

const createMaskAnnotation = (): AnnotationView => ({
    parent_sample_id: 'parent-sample-1',
    sample_id: 'annotation-1',
    annotation_type: 'segmentation_mask',
    annotation_label: { annotation_label_name: 'label-1' },
    annotation_collection_id: 'collection-1',
    created_at: new Date('1970-01-01T00:00:00.000Z'),
    segmentation_details: { x: 0, y: 0, width: 1, height: 1, segmentation_mask: [0, 1] }
});

// Renders a mask with the original pixel and both stroke pixels set.
const renderWithMask = (brushShape: 'freehand' | 'polygon' = 'freehand') => {
    mockAnnotationContext.annotationId = 'annotation-1';
    decodeRLEToBinaryMaskMock.mockImplementation(() => {
        const mask = new Uint8Array(MASK_SIZE * MASK_SIZE);
        [ORIGINAL_PIXEL, pixelIndex(PRESSED_POINT), pixelIndex(MOVED_POINT)].forEach((pixel) => {
            mask[pixel] = 1;
        });
        return mask;
    });
    const props = {
        sample: { width: MASK_SIZE, height: MASK_SIZE, annotations: [createMaskAnnotation()] },
        mousePosition: null,
        collectionId: 'collection-1',
        brushSize: 1,
        brushShape,
        scale: 1,
        isPanning: false,
        sampleId: 'sample-1',
        drawerStrokeColor: 'rgb(0, 0, 255)',
        previewOpacity: 0.3,
        refetch: vi.fn()
    };
    const result = render(SampleEraserRect, { props });
    const eraserRect = result.container.querySelector('rect') as SVGRectElement;
    return { ...result, props, eraserRect };
};

describe('SampleEraserRect', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockAnnotationContext.annotationId = null;
        mockAnnotationContext.isDrawing = false;
        isAnnotationLockedMock.mockReturnValue(false);
    });

    afterEach(() => vi.restoreAllMocks());

    it('draws the eraser preview with the given opacity', () => {
        // jsdom has no 2D canvas; the preview renderer skips drawing without one.
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

        const { container } = render(SampleEraserRect, {
            props: {
                sample: { width: 100, height: 100, annotations: [] },
                mousePosition: null,
                collectionId: 'collection-1',
                brushSize: 10,
                brushShape: 'freehand' as const,
                scale: 1,
                isPanning: false,
                sampleId: 'sample-1',
                drawerStrokeColor: 'rgb(0, 0, 255)',
                previewOpacity: 0.3,
                refetch: vi.fn()
            }
        });

        expect(container.querySelector('foreignObject')?.getAttribute('opacity')).toBe('0.3');
    });

    it('outlines the exact pixels the eraser paints under the cursor', () => {
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

        const { container } = render(SampleEraserRect, {
            props: {
                sample: { width: 100, height: 100, annotations: [] },
                mousePosition: { x: 3.7, y: 5.2 },
                collectionId: 'collection-1',
                brushSize: 2,
                brushShape: 'freehand' as const,
                scale: 1,
                isPanning: false,
                sampleId: 'sample-1',
                drawerStrokeColor: 'rgb(0, 0, 255)',
                previewOpacity: 0.3,
                refetch: vi.fn()
            }
        });

        expect(container.querySelector('path')?.getAttribute('d')).toBe('M3 4H5V5H5V6H3V5H3V4Z');
    });

    it('shows a circle around the eraser pixels for a size above 3', () => {
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

        const { container } = render(SampleEraserRect, {
            props: {
                sample: { width: 100, height: 100, annotations: [] },
                mousePosition: { x: 10.4, y: 19.6 },
                collectionId: 'collection-1',
                brushSize: 4,
                brushShape: 'freehand' as const,
                scale: 1,
                isPanning: false,
                sampleId: 'sample-1',
                drawerStrokeColor: 'rgb(0, 0, 255)',
                previewOpacity: 0.3,
                refetch: vi.fn()
            }
        });

        const circle = container.querySelector('circle');
        expect([
            circle?.getAttribute('cx'),
            circle?.getAttribute('cy'),
            circle?.getAttribute('r')
        ]).toEqual(['10', '20', '2']);
    });

    it('ignores a pointer up without a pointer down while another tool is drawing', async () => {
        usePixelCanvases();
        const { eraserRect } = renderWithMask();
        // For example, the shared drawing flag stayed on after another tool.
        mockAnnotationContext.isDrawing = true;

        await fireEvent.pointerUp(eraserRect, { pointerId: 1 });

        expect(finishEraseMock).not.toHaveBeenCalled();
    });

    it('completes an erase stroke when the annotations refresh during the stroke', async () => {
        usePixelCanvases();
        const { eraserRect, rerender, props } = renderWithMask();

        await fireEvent.pointerDown(eraserRect, { pointerId: 1 });
        await rerender({
            ...props,
            sample: { ...props.sample, annotations: [createMaskAnnotation()] }
        });
        getImageCoordsMock.mockReturnValueOnce(MOVED_POINT);
        await fireEvent.pointerMove(eraserRect, { pointerId: 1 });
        await fireEvent.pointerUp(eraserRect, { pointerId: 1 });

        expect(finishEraseMock).toHaveBeenCalledTimes(1);
        const savedMask = finishEraseMock.mock.calls[0][0];
        expect([
            savedMask[ORIGINAL_PIXEL],
            savedMask[pixelIndex(PRESSED_POINT)],
            savedMask[pixelIndex(MOVED_POINT)]
        ]).toEqual([1, 0, 0]);
    });

    it('cuts a closed polygon out of the mask', () => {
        usePixelCanvases();
        const { eraserRect } = renderWithMask('polygon');

        drawPolygon(eraserRect, [
            [9, 11],
            [12, 11],
            [12, 14],
            [9, 14]
        ]);

        expect(finishEraseMock).toHaveBeenCalledTimes(1);
        const savedMask = finishEraseMock.mock.calls[0][0];
        expect([
            savedMask[ORIGINAL_PIXEL],
            savedMask[pixelIndex(PRESSED_POINT)],
            savedMask[pixelIndex(MOVED_POINT)]
        ]).toEqual([1, 0, 1]);
    });

    it('does not erase a locked mask with a polygon', () => {
        usePixelCanvases();
        const { eraserRect } = renderWithMask('polygon');
        isAnnotationLockedMock.mockReturnValue(true);

        drawPolygon(eraserRect, [
            [9, 11],
            [12, 11],
            [12, 14],
            [9, 14]
        ]);

        expect(finishEraseMock).not.toHaveBeenCalled();
        expect(isAnnotationLockedMock).toHaveBeenCalledWith('annotation-1');
    });

    it('does not erase a mask that gets locked during the polygon draft', () => {
        usePixelCanvases();
        const { eraserRect } = renderWithMask('polygon');
        (
            [
                [9, 11],
                [12, 11],
                [12, 14]
            ] as const
        ).forEach((point) => clickPolygonPoint(eraserRect, [...point]));
        isAnnotationLockedMock.mockReturnValue(true);

        fireEvent.keyDown(window, { key: 'Enter' });

        expect(finishEraseMock).not.toHaveBeenCalled();
        expect(mockAnnotationContext.isDrawing).toBe(false);
    });
});
