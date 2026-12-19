import { fireEvent, render } from '@testing-library/svelte';
import { tick } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type { useSegmentationMaskBrush } from '$lib/hooks/useSegmentationMaskBrush';
import SampleSegmentationMaskRect from './SampleSegmentationMaskRect/SampleSegmentationMaskRect.svelte';
import { usePixelCanvases } from './mockPixelCanvas';
import { clickPolygonPoint, drawPolygon } from './MaskPolygonDrawer/mockPolygonClicks';
import type { PolygonPoint } from '$lib/utils';
import type { MaskShape } from '$lib/contexts/SampleDetailsToolbar.svelte';

type FinishBrush = ReturnType<typeof useSegmentationMaskBrush>['finishBrush'];

const {
    mockAnnotationContext,
    isAnnotationLockedMock,
    setAnnotationId,
    setIsDrawing,
    committedSampleIds,
    useSegmentationMaskBrushMock,
    decodeRLEToBinaryMaskMock,
    getImageCoordsFromMouseMock,
    withAlphaMock,
    trackEventMock
} = vi.hoisted(() => {
    const context = {
        annotationId: null as string | null,
        isDrawing: false,
        isOnAnnotationDetailsView: false
    };

    const setAnnotationIdMock = vi.fn((id: string | null) => {
        context.annotationId = id;
    });
    const setIsDrawingMock = vi.fn((value: boolean) => {
        context.isDrawing = value;
    });
    const isAnnotationLocked = vi.fn<(annotationId?: string | null) => boolean>(() => false);

    const sampleIds: string[] = [];
    const brushHookMock = vi.fn((params: { sampleId: string }) => ({
        finishBrush: vi.fn<FinishBrush>(async () => {
            sampleIds.push(params.sampleId);
            return true;
        })
    }));

    const decodeRLEToBinaryMask = vi.fn();
    const getImageCoordsFromMouse = vi.fn(() => ({ x: 10, y: 12 }));
    const withAlpha = vi.fn(() => 'rgba(0, 0, 255, 0.25)');

    return {
        mockAnnotationContext: context,
        isAnnotationLockedMock: isAnnotationLocked,
        setAnnotationId: setAnnotationIdMock,
        setIsDrawing: setIsDrawingMock,
        committedSampleIds: sampleIds,
        useSegmentationMaskBrushMock: brushHookMock,
        decodeRLEToBinaryMaskMock: decodeRLEToBinaryMask,
        getImageCoordsFromMouseMock: getImageCoordsFromMouse,
        withAlphaMock: withAlpha,
        trackEventMock: vi.fn()
    };
});

vi.mock('$lib/hooks', async (importOriginal) => ({
    ...(await importOriginal<typeof import('$lib/hooks')>()),
    usePostHog: () => ({ trackEvent: trackEventMock })
}));

vi.mock('$app/state', () => ({
    page: {
        params: {
            dataset_id: 'dataset-1'
        }
    }
}));

vi.mock('$lib/components/SampleAnnotation/utils', () => ({
    decodeRLEToBinaryMask: decodeRLEToBinaryMaskMock,
    getImageCoordsFromMouse: getImageCoordsFromMouseMock
}));

vi.mock('$lib/utils/colorConvert', async (importOriginal) => ({
    ...(await importOriginal<typeof import('$lib/utils/colorConvert')>()),
    withAlpha: withAlphaMock
}));

vi.mock(
    '$lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor',
    () => ({
        default: vi.fn(() => ({ r: 0, g: 0, b: 255, a: 255 }))
    })
);

const { updateAnnotationOrThrowMock } = vi.hoisted(() => ({
    updateAnnotationOrThrowMock: vi.fn<() => Promise<void>>(async () => {})
}));

vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    useAnnotationLabelContext: () => ({
        context: mockAnnotationContext,
        setIsDrawing,
        setAnnotationId,
        isAnnotationLocked: isAnnotationLockedMock
    })
}));

vi.mock('$lib/hooks/useAnnotation/useAnnotation', () => ({
    useAnnotation: () => ({
        updateAnnotationOrThrow: updateAnnotationOrThrowMock
    })
}));

vi.mock('$lib/hooks/useAnnotationLabels/useAnnotationLabels', () => ({
    useAnnotationLabels: () => ({
        data: [],
        refetch: vi.fn()
    })
}));

vi.mock('$lib/hooks/useAnnotationCollections/useAnnotationCollections', () => ({
    useAnnotationCollections: () => ({ data: [] })
}));

vi.mock('$lib/hooks/useCollection/useCollection', () => ({
    useCollectionWithChildren: () => ({
        refetch: vi.fn()
    })
}));

vi.mock('$lib/hooks/useSegmentationMaskBrush', () => ({
    useSegmentationMaskBrush: useSegmentationMaskBrushMock
}));

vi.mock('$lib/hooks/useDeleteAnnotation/useDeleteAnnotation', () => ({
    useDeleteAnnotation: () => ({
        deleteAnnotation: vi.fn()
    })
}));

const baseProps = {
    collectionId: 'collection-1',
    brushSize: 10,
    shape: 'freehand' as const,
    scale: 1,
    isPanning: false,
    drawerStrokeColor: 'rgb(0, 0, 255)',
    previewOpacity: 0.4,
    mousePosition: null,
    refetch: vi.fn()
};

type ScheduledFrame = {
    id: number;
    callback: FrameRequestCallback;
};

type Mock2dContext = {
    clearRect: ReturnType<typeof vi.fn>;
    createImageData: ReturnType<typeof vi.fn>;
    putImageData: ReturnType<typeof vi.fn>;
    drawImage: ReturnType<typeof vi.fn>;
    fillRect: ReturnType<typeof vi.fn>;
    getImageData: ReturnType<typeof vi.fn>;
    beginPath: ReturnType<typeof vi.fn>;
    arc: ReturnType<typeof vi.fn>;
    fill: ReturnType<typeof vi.fn>;
    moveTo: ReturnType<typeof vi.fn>;
    lineTo: ReturnType<typeof vi.fn>;
    stroke: ReturnType<typeof vi.fn>;
    globalCompositeOperation: string;
    fillStyle: string;
    strokeStyle: string;
    lineWidth: number;
    lineCap: CanvasLineCap;
    lineJoin: CanvasLineJoin;
};

let nextFrameId = 1;
let scheduledFrames: ScheduledFrame[] = [];
let mockCanvasContext: Mock2dContext;

const runNextFrame = async () => {
    const next = scheduledFrames.shift();
    expect(next).toBeTruthy();
    next!.callback(16);
    await tick();
};

const getDrawingRect = (container: HTMLElement): SVGRectElement => {
    const drawingRect = container.querySelector('rect');
    expect(drawingRect).not.toBeNull();
    return drawingRect as SVGRectElement;
};

const getPreviewLayer = (container: HTMLElement): SVGForeignObjectElement => {
    const previewLayer = container.querySelector('foreignObject');
    expect(previewLayer).not.toBeNull();
    return previewLayer as SVGForeignObjectElement;
};

const MASK_SIZE = 20;
const ORIGINAL_PIXEL = 0;
const PRESSED_POINT = { x: 10, y: 12 };
const MOVED_POINT = { x: 15, y: 12 };

const pixelIndex = (point: { x: number; y: number }) => point.y * MASK_SIZE + point.x;

interface SavedStroke {
    mask: Uint8Array;
    isDrawing: boolean;
}

// Records each saved mask and whether the stroke was still in progress, as finishBrush
// saves only then.
const recordSavedStrokes = (): SavedStroke[] => {
    const savedStrokes: SavedStroke[] = [];
    useSegmentationMaskBrushMock.mockImplementationOnce(() => ({
        finishBrush: vi.fn<FinishBrush>(async (mask) => {
            if (!mask) return false;
            savedStrokes.push({ mask, isDrawing: mockAnnotationContext.isDrawing });
            return true;
        })
    }));
    return savedStrokes;
};

const createMaskAnnotation = (): AnnotationView => ({
    parent_sample_id: 'parent-sample-1',
    sample_id: 'annotation-1',
    annotation_type: 'segmentation_mask',
    annotation_label: { annotation_label_name: 'label-1' },
    annotation_collection_id: 'collection-1',
    created_at: new Date('1970-01-01T00:00:00.000Z'),
    segmentation_details: {
        x: 0,
        y: 0,
        width: 1,
        height: 1,
        segmentation_mask: [ORIGINAL_PIXEL, 1]
    }
});

const renderWithMask = (shape: MaskShape = 'freehand') => {
    mockAnnotationContext.annotationId = 'annotation-1';
    decodeRLEToBinaryMaskMock.mockImplementation(() => {
        const mask = new Uint8Array(MASK_SIZE * MASK_SIZE);
        mask[ORIGINAL_PIXEL] = 1;
        return mask;
    });
    const props = {
        ...baseProps,
        brushSize: 1,
        shape,
        sampleId: 'sample-1',
        sample: { width: MASK_SIZE, height: MASK_SIZE, annotations: [createMaskAnnotation()] }
    };
    return { ...render(SampleSegmentationMaskRect, { props }), props };
};

describe('SampleSegmentationMaskRect', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        // The brush hook runs only on a save, so a test without one leaves its mock queued.
        useSegmentationMaskBrushMock.mockReset();
        isAnnotationLockedMock.mockReturnValue(false);
        mockAnnotationContext.annotationId = null;
        mockAnnotationContext.isDrawing = false;
        mockAnnotationContext.isOnAnnotationDetailsView = false;
        committedSampleIds.length = 0;
        nextFrameId = 1;
        scheduledFrames = [];
        baseProps.refetch.mockReset();

        mockCanvasContext = {
            clearRect: vi.fn(),
            createImageData: vi.fn((width: number, height: number) => ({
                data: new Uint8ClampedArray(width * height * 4),
                width,
                height
            })),
            putImageData: vi.fn(),
            drawImage: vi.fn(),
            fillRect: vi.fn(),
            getImageData: vi.fn((x: number, y: number, width: number, height: number) => ({
                data: new Uint8ClampedArray(width * height * 4),
                width,
                height
            })),
            beginPath: vi.fn(),
            arc: vi.fn(),
            fill: vi.fn(),
            moveTo: vi.fn(),
            lineTo: vi.fn(),
            stroke: vi.fn(),
            globalCompositeOperation: 'source-over',
            fillStyle: 'black',
            strokeStyle: 'black',
            lineWidth: 1,
            lineCap: 'round',
            lineJoin: 'round'
        };

        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(
            (contextId: string) => {
                if (contextId !== '2d') return null;
                return mockCanvasContext as unknown as CanvasRenderingContext2D;
            }
        );

        vi.stubGlobal(
            'requestAnimationFrame',
            vi.fn((callback: FrameRequestCallback) => {
                const id = nextFrameId++;
                scheduledFrames.push({ id, callback });
                return id;
            })
        );

        vi.stubGlobal(
            'cancelAnimationFrame',
            vi.fn((id: number) => {
                scheduledFrames = scheduledFrames.filter(
                    (scheduledFrame) => scheduledFrame.id !== id
                );
            })
        );
    });

    afterEach(() => {
        vi.restoreAllMocks();
        vi.unstubAllGlobals();
    });

    it('outlines the exact pixels the brush paints under the cursor', () => {
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                brushSize: 2,
                mousePosition: { x: 3.7, y: 5.2 },
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        expect(container.querySelector('path')?.getAttribute('d')).toBe('M3 4H5V5H5V6H3V5H3V4Z');
    });

    it('outlines a single pixel for a 1 px brush', () => {
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                brushSize: 1,
                mousePosition: { x: 3.7, y: 5.2 },
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        expect(container.querySelector('path')?.getAttribute('d')).toBe('M3 5H4V6H3V5Z');
    });

    it('shows a circle around the brush pixels for a size above 3', () => {
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                brushSize: 4,
                mousePosition: { x: 10.4, y: 19.6 },
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        const circle = container.querySelector('circle');
        expect([
            circle?.getAttribute('cx'),
            circle?.getAttribute('cy'),
            circle?.getAttribute('r')
        ]).toEqual(['10', '20', '2']);
    });

    it('uses the latest sample id for brush commit after rerender', async () => {
        const { container, rerender } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        await rerender({
            ...baseProps,
            sampleId: 'sample-2',
            sample: { width: 100, height: 100, annotations: [] }
        });

        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, {
            pointerId: 1,
            clientX: 20,
            clientY: 20
        });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(committedSampleIds).toEqual(['sample-2']);
    });

    it('renders preview only after the animation frame callback runs', async () => {
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        const drawingRect = getDrawingRect(container);
        await fireEvent.pointerDown(drawingRect, {
            pointerId: 1,
            clientX: 20,
            clientY: 20
        });

        expect(requestAnimationFrame).toHaveBeenCalledTimes(1);
        expect(mockCanvasContext.drawImage).not.toHaveBeenCalled();
        expect(getPreviewLayer(container).classList.contains('previewHidden')).toBe(true);

        await runNextFrame();

        expect(mockCanvasContext.drawImage).toHaveBeenCalledTimes(1);
        expect(getPreviewLayer(container).classList.contains('previewHidden')).toBe(false);
        expect(getPreviewLayer(container).getAttribute('opacity')).toBe('0.4');
    });

    it('replaces a queued preview animation frame with the latest update', async () => {
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        const drawingRect = getDrawingRect(container);
        await fireEvent.pointerDown(drawingRect, {
            pointerId: 1,
            clientX: 20,
            clientY: 20
        });
        await fireEvent.pointerMove(drawingRect, {
            pointerId: 1,
            clientX: 21,
            clientY: 21
        });

        expect(requestAnimationFrame).toHaveBeenCalledTimes(2);
        expect(cancelAnimationFrame).toHaveBeenCalledTimes(1);
        expect(cancelAnimationFrame).toHaveBeenCalledWith(1);
        expect(scheduledFrames).toHaveLength(1);
        expect(scheduledFrames[0]?.id).toBe(2);
    });

    it('cancels scheduled preview updates when the component unmounts', async () => {
        const { container, unmount } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        const drawingRect = getDrawingRect(container);
        await fireEvent.pointerDown(drawingRect, {
            pointerId: 1,
            clientX: 20,
            clientY: 20
        });

        unmount();

        expect(cancelAnimationFrame).toHaveBeenCalledTimes(1);
        expect(cancelAnimationFrame).toHaveBeenCalledWith(1);
        expect(scheduledFrames).toHaveLength(0);
    });

    it('cancels a scheduled preview update when annotation state is reset by rerender', async () => {
        mockAnnotationContext.annotationId = 'annotation-1';

        const { container, rerender } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sampleId: 'sample-1',
                sample: {
                    width: 100,
                    height: 100,
                    annotations: [
                        {
                            parent_sample_id: 'parent-sample-1',
                            sample_id: 'annotation-1',
                            annotation_type: 'segmentation_mask',
                            annotation_label: { annotation_label_name: 'label-1' },
                            annotation_collection_id: 'collection-1',
                            created_at: new Date('1970-01-01T00:00:00.000Z'),
                            segmentation_details: {
                                x: 0,
                                y: 0,
                                width: 100,
                                height: 100,
                                segmentation_mask: null
                            }
                        }
                    ]
                }
            }
        });

        const drawingRect = getDrawingRect(container);
        await fireEvent.pointerDown(drawingRect, {
            pointerId: 1,
            clientX: 20,
            clientY: 20
        });

        await rerender({
            ...baseProps,
            sampleId: 'sample-1',
            sample: { width: 100, height: 100, annotations: [] }
        });

        expect(cancelAnimationFrame).toHaveBeenCalledTimes(1);
        expect(cancelAnimationFrame).toHaveBeenCalledWith(1);
        expect(scheduledFrames).toHaveLength(0);
    });

    it('returns the same in-flight promise for concurrent requestLabel calls', async () => {
        let capturedRequestLabel: (() => Promise<string | null>) | undefined;

        useSegmentationMaskBrushMock.mockImplementation((params) => {
            capturedRequestLabel = (params as { requestLabel?: () => Promise<string | null> })
                .requestLabel;
            return { finishBrush: vi.fn() };
        });

        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] }
            }
        });

        const drawingRect = getDrawingRect(container);
        await fireEvent.pointerDown(drawingRect, {
            pointerId: 1,
            clientX: 20,
            clientY: 20
        });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(capturedRequestLabel).toBeDefined();

        const first = capturedRequestLabel!();
        const second = capturedRequestLabel!();

        expect(second).toBe(first);
    });

    it('notifies pending state while finishBrush is in flight', async () => {
        let resolveFinishBrush: ((isSaved: boolean) => void) | undefined;
        const finishBrush = vi.fn(
            () =>
                new Promise<boolean>((resolve) => {
                    resolveFinishBrush = resolve;
                })
        );
        useSegmentationMaskBrushMock.mockReturnValueOnce({ finishBrush });
        const onFinishBrushPendingChange = vi.fn();

        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sampleId: 'sample-1',
                sample: { width: 100, height: 100, annotations: [] },
                onFinishBrushPendingChange
            }
        });

        const drawingRect = getDrawingRect(container);
        await fireEvent.pointerDown(drawingRect, {
            pointerId: 1,
            clientX: 20,
            clientY: 20
        });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(onFinishBrushPendingChange).toHaveBeenCalledWith({
            operation: 'brush-1',
            isPending: true
        });

        resolveFinishBrush?.(true);
        await tick();

        expect(onFinishBrushPendingChange).toHaveBeenLastCalledWith({
            operation: 'brush-1',
            isPending: false
        });
    });
    it('keeps the mask when a pointer up comes without a pointer down', async () => {
        usePixelCanvases();
        const savedStrokes = recordSavedStrokes();
        const { container } = renderWithMask();
        const drawingRect = getDrawingRect(container);

        // For example, the mouse button was pressed outside the image.
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });
        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        const savedMask = savedStrokes.at(-1)!.mask;
        expect([savedMask[ORIGINAL_PIXEL], savedMask[pixelIndex(PRESSED_POINT)]]).toEqual([1, 1]);
        expect(savedStrokes).toHaveLength(1);
    });

    it('completes a stroke when the annotations refresh during the stroke', async () => {
        usePixelCanvases();
        const savedStrokes = recordSavedStrokes();
        const { container, rerender, props } = renderWithMask();
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        await rerender({
            ...props,
            sample: { ...props.sample, annotations: [createMaskAnnotation()] }
        });
        getImageCoordsFromMouseMock.mockReturnValueOnce(MOVED_POINT);
        await fireEvent.pointerMove(drawingRect, { pointerId: 1 });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(savedStrokes).toHaveLength(1);
        const { mask, isDrawing } = savedStrokes[0];
        expect(isDrawing).toBe(true);
        expect([mask[ORIGINAL_PIXEL], mask[pixelIndex(MOVED_POINT)]]).toEqual([1, 1]);
    });

    it('tracks the draw start of the stroke after a cancelled stroke', async () => {
        const { container, rerender, props } = renderWithMask();
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        // The annotation is gone, so the stroke is cancelled.
        await rerender({ ...props, sample: { ...props.sample, annotations: [] } });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });
        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });

        const drawStartEvents = trackEventMock.mock.calls.filter(
            ([eventName]) => eventName === 'annotation_draw_started'
        );
        expect(drawStartEvents).toHaveLength(2);
    });

    it('adds a closed polygon to the mask', () => {
        usePixelCanvases();
        const savedStrokes = recordSavedStrokes();
        const { container } = renderWithMask('polygon');

        drawPolygon(getDrawingRect(container), [
            [2, 2],
            [6, 2],
            [6, 6],
            [2, 6]
        ]);

        expect(savedStrokes).toHaveLength(1);
        const { mask, isDrawing } = savedStrokes[0];
        expect(isDrawing).toBe(true);
        const insidePixel = pixelIndex({ x: 3, y: 3 });
        const outsidePixel = pixelIndex({ x: 8, y: 8 });
        expect([mask[ORIGINAL_PIXEL], mask[insidePixel], mask[outsidePixel]]).toEqual([1, 1, 0]);
        expect(trackEventMock).toHaveBeenCalledWith(
            'annotation_draw_started',
            expect.objectContaining({ tool: 'polygon', annotation_type: 'segmentation_mask' })
        );
    });

    it('does not draw a polygon on a locked mask', () => {
        usePixelCanvases();
        const savedStrokes = recordSavedStrokes();
        const { container } = renderWithMask('polygon');
        isAnnotationLockedMock.mockReturnValue(true);

        drawPolygon(getDrawingRect(container), [
            [2, 2],
            [6, 2],
            [6, 6]
        ]);

        expect(savedStrokes).toHaveLength(0);
        expect(isAnnotationLockedMock).toHaveBeenCalledWith('annotation-1');
    });

    describe('with an open polygon draft', () => {
        const startDraft = (container: HTMLElement) => {
            const rect = getDrawingRect(container);
            (
                [
                    [2, 2],
                    [6, 2],
                    [6, 6]
                ] as const
            ).forEach((point) => clickPolygonPoint(rect, [...point]));
        };

        it('does not save when the mask gets locked', () => {
            usePixelCanvases();
            const savedStrokes = recordSavedStrokes();
            const { container } = renderWithMask('polygon');
            startDraft(container);
            isAnnotationLockedMock.mockReturnValue(true);

            fireEvent.keyDown(window, { key: 'Enter' });

            expect(savedStrokes).toHaveLength(0);
            expect(mockAnnotationContext.isDrawing).toBe(false);
        });

        it('does not save as a new mask when the mask is removed', async () => {
            usePixelCanvases();
            const savedStrokes = recordSavedStrokes();
            const { container, props, rerender } = renderWithMask('polygon');
            startDraft(container);

            await rerender({ ...props, sample: { ...props.sample, annotations: [] } });
            fireEvent.keyDown(window, { key: 'Enter' });

            expect(savedStrokes).toHaveLength(0);
            expect(mockAnnotationContext.isDrawing).toBe(false);
        });
    });

    it('does not add a polygon to the next new mask when its class picker is cancelled', async () => {
        usePixelCanvases();
        const savedMasks: Uint8Array[] = [];
        const saveResults = [false, true];
        useSegmentationMaskBrushMock.mockImplementationOnce(() => ({
            finishBrush: vi.fn<FinishBrush>(async (mask) => {
                if (!mask) return false;
                savedMasks.push(mask);
                return saveResults[savedMasks.length - 1];
            })
        }));
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                shape: 'polygon',
                sampleId: 'sample-1',
                sample: { width: MASK_SIZE, height: MASK_SIZE, annotations: [] }
            }
        });
        const rect = getDrawingRect(container);

        drawPolygon(rect, [
            [1, 1],
            [3, 1],
            [3, 3],
            [1, 3]
        ]);
        // Lets the cancelled save finish before the next polygon.
        await new Promise((resolve) => setTimeout(resolve));
        drawPolygon(rect, [
            [6, 6],
            [9, 6],
            [9, 9],
            [6, 9]
        ]);

        expect(savedMasks).toHaveLength(2);
        const firstPolygonPixel = pixelIndex({ x: 2, y: 2 });
        const secondPolygonPixel = pixelIndex({ x: 7, y: 7 });
        expect([savedMasks[1][firstPolygonPixel], savedMasks[1][secondPolygonPixel]]).toEqual([
            0, 1
        ]);
    });

    it('does not build a polygon on a save that is still pending', async () => {
        usePixelCanvases();
        const savedMasks: Uint8Array[] = [];
        let failFirstSave: (() => void) | undefined;
        useSegmentationMaskBrushMock.mockImplementationOnce(() => ({
            finishBrush: vi.fn<FinishBrush>(async (mask) => {
                if (!mask) return false;
                savedMasks.push(mask);
                if (savedMasks.length > 1) return true;
                return new Promise<boolean>((resolve) => {
                    failFirstSave = () => resolve(false);
                });
            })
        }));
        const { container } = renderWithMask('polygon');
        const rect = getDrawingRect(container);
        const firstPolygon: PolygonPoint[] = [
            [1, 1],
            [3, 1],
            [3, 3],
            [1, 3]
        ];
        const secondPolygon: PolygonPoint[] = [
            [6, 6],
            [9, 6],
            [9, 9],
            [6, 9]
        ];

        drawPolygon(rect, firstPolygon);
        drawPolygon(rect, secondPolygon);
        expect(savedMasks).toHaveLength(1);

        failFirstSave?.();
        await new Promise((resolve) => setTimeout(resolve));
        drawPolygon(rect, secondPolygon);

        expect(savedMasks).toHaveLength(2);
        const firstPolygonPixel = pixelIndex({ x: 2, y: 2 });
        const secondPolygonPixel = pixelIndex({ x: 7, y: 7 });
        expect([savedMasks[1][firstPolygonPixel], savedMasks[1][secondPolygonPixel]]).toEqual([
            0, 1
        ]);
    });

    it('gives finishBrush an update that fails when the server rejects it', async () => {
        usePixelCanvases();
        const serverError = new Error('server down');
        updateAnnotationOrThrowMock.mockRejectedValueOnce(serverError);
        let updateResult: Promise<void> | undefined;
        useSegmentationMaskBrushMock.mockImplementationOnce(() => ({
            finishBrush: vi.fn<FinishBrush>(async (_mask, _annotation, _labels, update) => {
                updateResult = update({
                    annotation_id: 'annotation-1',
                    collection_id: 'collection-1'
                });
                return true;
            })
        }));
        const { container } = renderWithMask('polygon');

        drawPolygon(getDrawingRect(container), [
            [2, 2],
            [6, 2],
            [6, 6]
        ]);

        await expect(updateResult).rejects.toBe(serverError);
    });
});
