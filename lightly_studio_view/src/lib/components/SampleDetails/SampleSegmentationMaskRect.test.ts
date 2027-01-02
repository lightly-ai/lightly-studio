import { fireEvent, render } from '@testing-library/svelte';
import { tick } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { MaskStroke } from '#lib/services/maskEditStore/index.ts';
import SampleSegmentationMaskRect from './SampleSegmentationMaskRect/SampleSegmentationMaskRect.svelte';
import { usePixelCanvases } from '#lib/testing/mockPixelCanvas.testHelpers.ts';
import type { useCommitMaskStroke } from './useCommitMaskStroke';
import { mockAnnotationContext } from './maskTool.testHelpers.svelte';
import { clickPolygonPoint, drawPolygon } from './MaskPolygonDrawer/MaskPolygonDrawer.testHelpers';
import type { MaskShape } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';

type UseCommitMaskStrokeParams = Parameters<typeof useCommitMaskStroke>[0];

const {
    commitStroke,
    useCommitMaskStrokeMock,
    getImageCoordsFromMouseMock,
    withAlphaMock,
    trackEventMock,
    isAnnotationLockedMock
} = vi.hoisted(() => {
    const commitStrokeMock = {
        begin: vi.fn(),
        commit: vi.fn(),
        currentMask: vi.fn()
    };
    return {
        commitStroke: commitStrokeMock,
        useCommitMaskStrokeMock: vi.fn<
            (params: UseCommitMaskStrokeParams) => typeof commitStrokeMock
        >(() => commitStrokeMock),
        getImageCoordsFromMouseMock: vi.fn(() => ({ x: 10, y: 12 })),
        withAlphaMock: vi.fn(() => 'rgba(0, 0, 255, 0.25)'),
        trackEventMock: vi.fn(),
        isAnnotationLockedMock: vi.fn<(annotationId?: string | null) => boolean>(() => false)
    };
});

vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/hooks/index.ts')>()),
    usePostHog: () => ({ trackEvent: trackEventMock })
}));

vi.mock('$app/state', () => ({
    page: {
        params: {
            dataset_id: 'dataset-1'
        }
    }
}));

vi.mock('#lib/components/SampleAnnotation/utils.ts', () => ({
    getImageCoordsFromMouse: getImageCoordsFromMouseMock
}));

vi.mock('#lib/utils/colorConvert.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/utils/colorConvert.ts')>()),
    withAlpha: withAlphaMock
}));

vi.mock(
    '#lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor.ts',
    () => ({
        default: vi.fn(() => ({ r: 0, g: 0, b: 255, a: 255 }))
    })
);

vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', async () => {
    const fixtures = await import('./maskTool.testHelpers.svelte');
    return {
        useAnnotationLabelContext: () => ({
            context: fixtures.mockAnnotationContext,
            setIsDrawing: fixtures.setIsDrawing,
            setAnnotationId: fixtures.setAnnotationId,
            isAnnotationLocked: isAnnotationLockedMock
        })
    };
});

vi.mock('./useCommitMaskStroke', async (importOriginal) => ({
    ...(await importOriginal<typeof import('./useCommitMaskStroke')>()),
    useCommitMaskStroke: useCommitMaskStrokeMock
}));

vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: () => ({
        data: [],
        refetch: vi.fn()
    })
}));

vi.mock('#lib/hooks/useAnnotationCollections/useAnnotationCollections.ts', () => ({
    useAnnotationCollections: () => ({ data: [] })
}));

const baseProps = {
    sampleId: 'sample-1',
    shape: 'freehand' as MaskShape,
    scale: 1,
    isPanning: false,
    collectionId: 'collection-1',
    brushSize: 10,
    drawerStrokeColor: 'rgb(0, 0, 255)',
    previewOpacity: 0.4,
    mousePosition: null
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

const ORIGINAL_MASK = new Uint8Array(MASK_SIZE * MASK_SIZE);
ORIGINAL_MASK[ORIGINAL_PIXEL] = 1;

interface HandedStroke {
    stroke: MaskStroke;
    handle: unknown;
    targetId: string | null;
}

// The strokes the component handed to `commit`, in order.
const handedStrokes = (): HandedStroke[] =>
    commitStroke.commit.mock.calls.map(([stroke, handle, targetId]) => ({
        stroke,
        handle,
        targetId
    }));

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
    commitStroke.currentMask.mockImplementation((annotationId: string | null) =>
        annotationId === 'annotation-1' ? ORIGINAL_MASK : null
    );
    const props = {
        ...baseProps,
        brushSize: 1,
        shape,
        sample: { width: MASK_SIZE, height: MASK_SIZE, annotations: [createMaskAnnotation()] }
    };
    return { ...render(SampleSegmentationMaskRect, { props }), props };
};

describe('SampleSegmentationMaskRect', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mockAnnotationContext.annotationId = null;
        mockAnnotationContext.isDrawing = false;
        mockAnnotationContext.isOnAnnotationDetailsView = false;
        mockAnnotationContext.lastCreatedAnnotationId = null;
        let handleCount = 0;
        commitStroke.begin.mockImplementation(() => ({ handle: ++handleCount }));
        commitStroke.commit.mockReturnValue({ kind: 'applied', annotationId: 'annotation-1' });
        commitStroke.currentMask.mockReturnValue(null);
        isAnnotationLockedMock.mockReturnValue(false);
        nextFrameId = 1;
        scheduledFrames = [];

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

    it('renders preview only after the animation frame callback runs', async () => {
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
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
            sample: { width: 100, height: 100, annotations: [] }
        });

        expect(cancelAnimationFrame).toHaveBeenCalledTimes(1);
        expect(cancelAnimationFrame).toHaveBeenCalledWith(1);
        expect(scheduledFrames).toHaveLength(0);
    });

    it('returns the same in-flight promise for concurrent requestLabel calls', () => {
        render(SampleSegmentationMaskRect, {
            props: { ...baseProps, sample: { width: 100, height: 100, annotations: [] } }
        });

        const { requestLabel } = useCommitMaskStrokeMock.mock.calls[0][0];
        const first = requestLabel();
        const second = requestLabel();

        expect(second).toBe(first);
    });

    it('draws the current mask from the store on pointer down', async () => {
        const { container } = renderWithMask();
        const changedPixel = ORIGINAL_PIXEL + 1;
        const changedMask = new Uint8Array(MASK_SIZE * MASK_SIZE);
        changedMask[changedPixel] = 1;
        commitStroke.currentMask.mockReturnValue(changedMask);

        await fireEvent.pointerDown(getDrawingRect(container), { pointerId: 1 });

        const drawnMask = mockCanvasContext.putImageData.mock.calls[0][0] as ImageData;
        expect([
            drawnMask.data[ORIGINAL_PIXEL * 4 + 3],
            drawnMask.data[changedPixel * 4 + 3]
        ]).toEqual([0, 255]);
    });

    it('hands only the stroke pixels to the store on pointer up', async () => {
        usePixelCanvases();
        const { container } = renderWithMask();
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(handedStrokes()).toEqual([
            {
                stroke: { tool: 'brush', mode: 'add', pixels: expect.any(Uint8Array) },
                handle: { handle: 1 },
                targetId: 'annotation-1'
            }
        ]);
        const { pixels } = handedStrokes()[0].stroke;
        expect([pixels[ORIGINAL_PIXEL], pixels[pixelIndex(PRESSED_POINT)]]).toEqual([0, 1]);
        expect(mockAnnotationContext.isDrawing).toBe(false);
    });

    it('starts the next stroke while the last one saves', async () => {
        commitStroke.commit.mockReturnValue(new Promise(() => {}));
        const { container } = render(SampleSegmentationMaskRect, {
            props: { ...baseProps, sample: { width: 100, height: 100, annotations: [] } }
        });
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });
        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(handedStrokes().map(({ handle, targetId }) => ({ handle, targetId }))).toEqual([
            { handle: { handle: 1 }, targetId: null },
            { handle: { handle: 2 }, targetId: null }
        ]);
    });

    it('keeps a stroke without a selection when a create selects its annotation mid-stroke', async () => {
        const { container, rerender } = render(SampleSegmentationMaskRect, {
            props: { ...baseProps, sample: { width: 100, height: 100, annotations: [] } }
        });
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        mockAnnotationContext.annotationId = 'annotation-1';
        mockAnnotationContext.lastCreatedAnnotationId = 'annotation-1';
        await rerender({
            ...baseProps,
            sample: { width: 100, height: 100, annotations: [createMaskAnnotation()] }
        });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(handedStrokes()).toMatchObject([{ handle: { handle: 1 }, targetId: null }]);
    });

    it('cancels a stroke without a selection when the user selects an annotation', async () => {
        const { container } = render(SampleSegmentationMaskRect, {
            props: {
                ...baseProps,
                sample: { width: 100, height: 100, annotations: [createMaskAnnotation()] }
            }
        });
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        mockAnnotationContext.annotationId = 'annotation-1';
        await tick();
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(commitStroke.commit).not.toHaveBeenCalled();
    });

    it('keeps a stroke on a created annotation that the annotations lack yet', async () => {
        mockAnnotationContext.annotationId = 'created-1';
        commitStroke.currentMask.mockReturnValue(ORIGINAL_MASK);
        const { container, rerender } = render(SampleSegmentationMaskRect, {
            props: { ...baseProps, sample: { width: 100, height: 100, annotations: [] } }
        });
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        // A refetch that started before the create returned.
        await rerender({
            ...baseProps,
            sample: { width: 100, height: 100, annotations: [createMaskAnnotation()] }
        });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(handedStrokes()).toMatchObject([{ handle: { handle: 1 }, targetId: 'created-1' }]);
    });

    it('cancels an open class picker when it unmounts', async () => {
        const { unmount } = render(SampleSegmentationMaskRect, {
            props: { ...baseProps, sample: { width: 100, height: 100, annotations: [] } }
        });
        const picking = useCommitMaskStrokeMock.mock.calls[0][0].requestLabel();

        unmount();

        expect(await picking).toBeNull();
    });

    it('sends nothing when it unmounts mid-stroke', async () => {
        const { container, unmount } = renderWithMask();

        await fireEvent.pointerDown(getDrawingRect(container), { pointerId: 1 });
        unmount();

        expect(commitStroke.commit).not.toHaveBeenCalled();
        expect(mockAnnotationContext.isDrawing).toBe(false);
    });

    it('keeps the mask when a pointer up comes without a pointer down', async () => {
        usePixelCanvases();
        const { container } = renderWithMask();
        const drawingRect = getDrawingRect(container);

        // For example, the mouse button was pressed outside the image.
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });
        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });

        expect(handedStrokes()).toHaveLength(1);
        const { pixels } = handedStrokes()[0].stroke;
        expect(pixels[pixelIndex(PRESSED_POINT)]).toBe(1);
    });

    it('completes a stroke when the annotations refresh during the stroke', async () => {
        usePixelCanvases();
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

        expect(handedStrokes()).toHaveLength(1);
        const { stroke, targetId } = handedStrokes()[0];
        expect(targetId).toBe('annotation-1');
        expect([
            stroke.pixels[pixelIndex(PRESSED_POINT)],
            stroke.pixels[pixelIndex(MOVED_POINT)]
        ]).toEqual([1, 1]);
    });

    it('tracks the draw start of the stroke after a cancelled stroke', async () => {
        const { container, rerender, props } = renderWithMask();
        const drawingRect = getDrawingRect(container);

        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });
        // The annotation is gone, so the stroke is cancelled.
        commitStroke.currentMask.mockReturnValue(null);
        await rerender({ ...props, sample: { ...props.sample, annotations: [] } });
        await fireEvent.pointerUp(drawingRect, { pointerId: 1 });
        await fireEvent.pointerDown(drawingRect, { pointerId: 1 });

        const drawStartEvents = trackEventMock.mock.calls.filter(
            ([eventName]) => eventName === 'annotation_draw_started'
        );
        expect(drawStartEvents).toHaveLength(2);
    });

    describe('with the polygon shape', () => {
        // Wider than the close radius, so only the click on the first vertex closes it.
        const SQUARE: [number, number][] = [
            [2, 2],
            [15, 2],
            [15, 15],
            [2, 15]
        ];

        it('hands the pixels of a closed polygon to the store as a brush stroke', () => {
            const { container } = renderWithMask('polygon');

            drawPolygon(getDrawingRect(container), SQUARE);

            expect(handedStrokes()).toEqual([
                {
                    stroke: { tool: 'brush', mode: 'add', pixels: expect.any(Uint8Array) },
                    handle: { handle: 1 },
                    targetId: 'annotation-1'
                }
            ]);
            const { pixels } = handedStrokes()[0].stroke;
            const insidePixel = pixelIndex({ x: 3, y: 3 });
            const outsidePixel = pixelIndex({ x: 18, y: 18 });
            // The stroke holds only the polygon; the store adds it to the mask.
            expect([pixels[ORIGINAL_PIXEL], pixels[insidePixel], pixels[outsidePixel]]).toEqual([
                0, 1, 0
            ]);
            expect(mockAnnotationContext.isDrawing).toBe(false);
            expect(trackEventMock).toHaveBeenCalledWith(
                'annotation_draw_started',
                expect.objectContaining({ tool: 'polygon', annotation_type: 'segmentation_mask' })
            );
        });

        it('does not draw a polygon on a locked mask', () => {
            isAnnotationLockedMock.mockReturnValue(true);
            const { container } = renderWithMask('polygon');

            drawPolygon(getDrawingRect(container), SQUARE);

            expect(commitStroke.begin).not.toHaveBeenCalled();
            expect(commitStroke.commit).not.toHaveBeenCalled();
            expect(isAnnotationLockedMock).toHaveBeenCalledWith('annotation-1');
        });

        it('hands nothing over when the mask is removed during the draft', async () => {
            const { container, props, rerender } = renderWithMask('polygon');
            const rect = getDrawingRect(container);
            SQUARE.slice(0, 3).forEach((point) => clickPolygonPoint(rect, point));

            commitStroke.currentMask.mockReturnValue(null);
            await rerender({ ...props, sample: { ...props.sample, annotations: [] } });
            await fireEvent.keyDown(window, { key: 'Enter' });

            expect(commitStroke.commit).not.toHaveBeenCalled();
            expect(mockAnnotationContext.isDrawing).toBe(false);
        });
    });
});
