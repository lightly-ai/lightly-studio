import { fireEvent, render } from '@testing-library/svelte';
import { tick } from 'svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { getAdjacentSamples } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import type * as DeleteNavigation from '#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts';
import type { MaskStroke } from '#lib/services/maskEditStore/index.ts';
import { usePixelCanvases } from '#lib/testing/mockPixelCanvas.testHelpers.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { mockAnnotationContext } from '../maskTool.testHelpers.svelte';
import SampleEraserRect from './SampleEraserRect.svelte';

const {
    commitStroke,
    getImageCoordsMock,
    gotoNextAnnotationMock,
    toastMock,
    useDeleteNavigationMock
} = vi.hoisted(() => ({
    useDeleteNavigationMock: vi.fn(),
    commitStroke: { begin: vi.fn(), commit: vi.fn(), currentMask: vi.fn() },
    getImageCoordsMock: vi.fn(() => ({ x: 10, y: 12 })),
    gotoNextAnnotationMock: vi.fn(),
    toastMock: { success: vi.fn(), error: vi.fn() }
}));

vi.mock('$app/state', () => ({ page: { params: { dataset_id: 'dataset-1' }, data: {} } }));

vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getAdjacentSamples: vi.fn().mockResolvedValue({ data: {} })
}));
vi.mock('#lib/contexts/SampleDetailsToolbar.svelte.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    useSampleDetailsToolbarContext: () => ({ setStatus: vi.fn() })
}));

vi.mock('svelte-sonner', () => ({ toast: toastMock }));

vi.mock('#lib/components/SampleAnnotation/utils.ts', () => ({
    getImageCoordsFromMouse: getImageCoordsMock
}));

vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', async () => {
    const fixtures = await import('../maskTool.testHelpers.svelte');
    return {
        useAnnotationLabelContext: () => ({
            context: fixtures.mockAnnotationContext,
            setIsDrawing: fixtures.setIsDrawing,
            setAnnotationId: fixtures.setAnnotationId
        })
    };
});

vi.mock('../useCommitMaskStroke', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../useCommitMaskStroke')>()),
    useCommitMaskStroke: () => commitStroke
}));

vi.mock('#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts', () => ({
    useAnnotationDeleteNavigation: useDeleteNavigationMock
}));

const MASK_SIZE = 20;
const ORIGINAL_PIXEL = 0;
const PRESSED_POINT = { x: 10, y: 12 };
const MOVED_POINT = { x: 15, y: 12 };

const pixelIndex = (point: { x: number; y: number }) => point.y * MASK_SIZE + point.x;

// A mask with the original pixel and both stroke pixels set.
const STORE_MASK = new Uint8Array(MASK_SIZE * MASK_SIZE);
[ORIGINAL_PIXEL, pixelIndex(PRESSED_POINT), pixelIndex(MOVED_POINT)].forEach((pixel) => {
    STORE_MASK[pixel] = 1;
});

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
    segmentation_details: { x: 0, y: 0, width: 1, height: 1, segmentation_mask: [0, 1] }
});

const baseProps = {
    mousePosition: null,
    collectionId: 'collection-1',
    brushSize: 1,
    drawerStrokeColor: 'rgb(0, 0, 255)',
    previewOpacity: 0.3
};

const renderEraser = (annotationId: string, annotations: AnnotationView[]) => {
    mockAnnotationContext.annotationId = annotationId;
    commitStroke.currentMask.mockImplementation((id: string | null) =>
        id === annotationId ? STORE_MASK : null
    );
    const props = { ...baseProps, sample: { width: MASK_SIZE, height: MASK_SIZE, annotations } };
    const result = render(SampleEraserRect, { props });
    const eraserRect = result.container.querySelector('rect') as SVGRectElement;
    return { ...result, props, eraserRect };
};

const renderWithMask = () => renderEraser('annotation-1', [createMaskAnnotation()]);

const eraseOnce = async (eraserRect: SVGRectElement) => {
    await fireEvent.pointerDown(eraserRect, { pointerId: 1 });
    await fireEvent.pointerUp(eraserRect, { pointerId: 1 });
};

const useRealDeleteNavigation = async () => {
    const actual = await vi.importActual<typeof DeleteNavigation>(
        '#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts'
    );
    useDeleteNavigationMock.mockImplementation(actual.useAnnotationDeleteNavigation);
};

describe('SampleEraserRect', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        useDeleteNavigationMock.mockReturnValue({ gotoNextAnnotation: gotoNextAnnotationMock });
        page.params.annotationId = 'annotation-1';
        mockAnnotationContext.annotationId = null;
        mockAnnotationContext.isDrawing = false;
        mockAnnotationContext.isOnAnnotationDetailsView = false;
        mockAnnotationContext.lastCreatedAnnotationId = null;
        let handleCount = 0;
        commitStroke.begin.mockImplementation(() => ({ handle: ++handleCount }));
        commitStroke.commit.mockReturnValue({ kind: 'applied', annotationId: 'annotation-1' });
        commitStroke.currentMask.mockReturnValue(null);
    });

    afterEach(() => vi.restoreAllMocks());

    it('draws the eraser preview with the given opacity', () => {
        // jsdom has no 2D canvas; the preview renderer skips drawing without one.
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

        const { container } = render(SampleEraserRect, {
            props: { ...baseProps, sample: { width: 100, height: 100, annotations: [] } }
        });

        expect(container.querySelector('foreignObject')?.getAttribute('opacity')).toBe('0.3');
    });

    it('outlines the exact pixels the eraser paints under the cursor', () => {
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

        const { container } = render(SampleEraserRect, {
            props: {
                ...baseProps,
                sample: { width: 100, height: 100, annotations: [] },
                mousePosition: { x: 3.7, y: 5.2 },
                brushSize: 2
            }
        });

        expect(container.querySelector('path')?.getAttribute('d')).toBe('M3 4H5V5H5V6H3V5H3V4Z');
    });

    it('shows a circle around the eraser pixels for a size above 3', () => {
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);

        const { container } = render(SampleEraserRect, {
            props: {
                ...baseProps,
                sample: { width: 100, height: 100, annotations: [] },
                mousePosition: { x: 10.4, y: 19.6 },
                brushSize: 4
            }
        });

        const circle = container.querySelector('circle');
        expect([
            circle?.getAttribute('cx'),
            circle?.getAttribute('cy'),
            circle?.getAttribute('r')
        ]).toEqual(['10', '20', '2']);
    });

    it('draws the current mask from the store on pointer down', async () => {
        const putImageData = vi.fn();
        vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
            clearRect: vi.fn(),
            createImageData: (width: number, height: number) => ({
                data: new Uint8ClampedArray(width * height * 4),
                width,
                height
            }),
            putImageData,
            fillRect: vi.fn(),
            drawImage: vi.fn()
        } as unknown as CanvasRenderingContext2D);
        // The annotations hold no mask, so the eraser must read the store.
        const { eraserRect } = renderEraser('annotation-1', []);

        await fireEvent.pointerDown(eraserRect, { pointerId: 1 });

        const drawnMask = putImageData.mock.calls[0][0] as ImageData;
        expect([
            drawnMask.data[ORIGINAL_PIXEL * 4 + 3],
            drawnMask.data[(ORIGINAL_PIXEL + 1) * 4 + 3]
        ]).toEqual([255, 0]);
    });

    it('hands { tool: "eraser", mode: "remove", pixels } to the store', async () => {
        usePixelCanvases();
        const { eraserRect } = renderWithMask();

        await eraseOnce(eraserRect);

        expect(handedStrokes()).toEqual([
            {
                stroke: { tool: 'eraser', mode: 'remove', pixels: expect.any(Uint8Array) },
                handle: { handle: 1 },
                targetId: 'annotation-1'
            }
        ]);
        const { pixels } = handedStrokes()[0].stroke;
        expect([pixels[ORIGINAL_PIXEL], pixels[pixelIndex(PRESSED_POINT)]]).toEqual([0, 1]);
        expect(mockAnnotationContext.isDrawing).toBe(false);
    });

    it('erases a created annotation that is not in the cache yet', async () => {
        usePixelCanvases();
        mockAnnotationContext.lastCreatedAnnotationId = 'created-1';
        const { eraserRect, rerender, props } = renderEraser('created-1', []);

        await fireEvent.pointerDown(eraserRect, { pointerId: 1 });
        // A reload mid-stroke whose data still lacks the created annotation.
        await rerender({ ...props, sample: { ...props.sample, annotations: [] } });
        getImageCoordsMock.mockReturnValueOnce(MOVED_POINT);
        await fireEvent.pointerMove(eraserRect, { pointerId: 1 });
        await fireEvent.pointerUp(eraserRect, { pointerId: 1 });

        expect(handedStrokes()).toHaveLength(1);
        expect(handedStrokes()[0].targetId).toBe('created-1');
        expect(toastMock.error).not.toHaveBeenCalled();
    });

    it('shows "No segmentation mask to erase" when the store has no mask', async () => {
        usePixelCanvases();
        const { eraserRect } = renderWithMask();
        commitStroke.currentMask.mockReturnValue(null);

        await eraseOnce(eraserRect);

        expect(toastMock.error).toHaveBeenCalledWith('No segmentation mask to erase');
        expect(commitStroke.commit).not.toHaveBeenCalled();
    });

    it('deselects and shows "Annotation deleted successfully" when the stroke deletes the annotation', async () => {
        usePixelCanvases();
        commitStroke.commit.mockReturnValue({ kind: 'deleted', annotationId: 'annotation-1' });
        const { eraserRect } = renderWithMask();

        await eraseOnce(eraserRect);

        expect(toastMock.success).toHaveBeenCalledWith('Annotation deleted successfully');
        expect(mockAnnotationContext.annotationId).toBeNull();
        expect(gotoNextAnnotationMock).not.toHaveBeenCalled();
    });

    it('goes to the next annotation on the annotation details page', async () => {
        usePixelCanvases();
        mockAnnotationContext.isOnAnnotationDetailsView = true;
        commitStroke.commit.mockReturnValue(
            Promise.resolve({ kind: 'deleted', annotationId: 'annotation-1' })
        );
        const { eraserRect } = renderWithMask();

        await eraseOnce(eraserRect);
        await vi.waitFor(() => expect(gotoNextAnnotationMock).toHaveBeenCalledTimes(1));

        expect(toastMock.success).toHaveBeenCalledWith('Annotation deleted successfully');
    });

    it('stays on the annotation that is open when the delete ends', async () => {
        usePixelCanvases();
        mockAnnotationContext.isOnAnnotationDetailsView = true;
        let finishDelete: (outcome: unknown) => void = () => {};
        commitStroke.commit.mockReturnValue(new Promise((resolve) => (finishDelete = resolve)));
        const { eraserRect } = renderWithMask();

        await eraseOnce(eraserRect);
        page.params.annotationId = 'annotation-2';
        finishDelete({ kind: 'deleted', annotationId: 'annotation-1' });
        await vi.waitFor(() => expect(toastMock.success).toHaveBeenCalled());

        expect(gotoNextAnnotationMock).not.toHaveBeenCalled();
    });

    it('requests the next annotation only on the annotation details page', async () => {
        usePixelCanvases();
        await useRealDeleteNavigation();
        mockAnnotationContext.annotationId = 'annotation-1';
        render(QueryHarness, {
            component: SampleEraserRect as never,
            childProps: { ...baseProps, sample: { width: 1, height: 1, annotations: [] } }
        });
        await tick();
        expect(getAdjacentSamples).not.toHaveBeenCalled();

        mockAnnotationContext.isOnAnnotationDetailsView = true;

        await vi.waitFor(() => expect(getAdjacentSamples).toHaveBeenCalledOnce());
        expect(getAdjacentSamples).toHaveBeenCalledWith(
            expect.objectContaining({ path: { sample_id: 'annotation-1' } })
        );
    });

    it('sends nothing when it unmounts mid-stroke', async () => {
        usePixelCanvases();
        const { eraserRect, unmount } = renderWithMask();

        await fireEvent.pointerDown(eraserRect, { pointerId: 1 });
        unmount();

        expect(commitStroke.commit).not.toHaveBeenCalled();
        expect(mockAnnotationContext.isDrawing).toBe(false);
    });

    it('ignores a pointer up without a pointer down while another tool is drawing', async () => {
        usePixelCanvases();
        const { eraserRect } = renderWithMask();
        // For example, the shared drawing flag stayed on after another tool.
        mockAnnotationContext.isDrawing = true;

        await fireEvent.pointerUp(eraserRect, { pointerId: 1 });

        expect(commitStroke.commit).not.toHaveBeenCalled();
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

        expect(handedStrokes()).toHaveLength(1);
        const { stroke, targetId } = handedStrokes()[0];
        expect(targetId).toBe('annotation-1');
        expect([
            stroke.pixels[ORIGINAL_PIXEL],
            stroke.pixels[pixelIndex(PRESSED_POINT)],
            stroke.pixels[pixelIndex(MOVED_POINT)]
        ]).toEqual([0, 1, 1]);
    });
});
