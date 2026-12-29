import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { ComponentProps } from 'svelte';
import type { useCommitMaskStroke } from '../useCommitMaskStroke';
import { mockAnnotationContext } from '../maskTool.testHelpers.svelte';
import SampleSlicRect from './SampleSlicRect.svelte';

type UseCommitMaskStrokeParams = Parameters<typeof useCommitMaskStroke>[0];

const {
    mockToolbarContext,
    commitStroke,
    useCommitMaskStrokeMock,
    loadSuperpixelsForImageMock,
    getImageCoordsFromMouseMock
} = vi.hoisted(() => {
    const toolbarContext = {
        status: 'slic' as const,
        slic: {
            level: 'medium' as 'coarse' | 'medium' | 'fine',
            status: 'idle' as 'idle' | 'computing' | 'ready' | 'error'
        }
    };
    const createResult = () => ({
        segmentation: {
            labels: new Int32Array([0, 1, 2]),
            width: 3,
            height: 1,
            boundaries: new Uint8Array([1, 1, 1]),
            pixelIndexes: new Uint32Array([0, 1, 2]),
            segmentOffsets: new Uint32Array([0, 1, 2, 3]),
            labelPixelIndexes: [[0], [1], [2]],
            segmentCount: 3
        },
        sourceWidth: 3,
        sourceHeight: 1,
        scaleX: 1,
        scaleY: 1,
        level: 'medium'
    });
    const commitStrokeMock = {
        begin: vi.fn(),
        commit: vi.fn(),
        currentMask: vi.fn()
    };

    return {
        mockToolbarContext: toolbarContext,
        commitStroke: commitStrokeMock,
        useCommitMaskStrokeMock: vi.fn<
            (params: UseCommitMaskStrokeParams) => typeof commitStrokeMock
        >(() => commitStrokeMock),
        loadSuperpixelsForImageMock: vi.fn(async () => createResult()),
        getImageCoordsFromMouseMock: () => ({ x: 1, y: 0 })
    };
});

vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1' } }
}));

vi.mock('#lib/components/SampleAnnotation/utils.ts', () => ({
    getImageCoordsFromMouse: getImageCoordsFromMouseMock,
    maskToDataUrl: (mask: Uint8Array) => `data:mask,${mask.join('')}`
}));

vi.mock(
    '#lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/parseColor.ts',
    () => ({
        default: vi.fn(() => ({ r: 0, g: 0, b: 255, a: 255 }))
    })
);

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

vi.mock('#lib/contexts/SampleDetailsToolbar.svelte.ts', () => ({
    useSampleDetailsToolbarContext: () => ({
        context: mockToolbarContext,
        setSlicStatus(status: 'idle' | 'computing' | 'ready' | 'error') {
            mockToolbarContext.slic.status = status;
        }
    })
}));

vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/hooks/index.ts')>()),
    useAnnotationLabels: () => ({ data: [] })
}));

vi.mock('../useCommitMaskStroke', async (importOriginal) => ({
    ...(await importOriginal<typeof import('../useCommitMaskStroke')>()),
    useCommitMaskStroke: useCommitMaskStrokeMock
}));

vi.mock('#lib/utils/slic.ts', () => ({
    loadSuperpixelsForImage: loadSuperpixelsForImageMock
}));

const defaultProps: ComponentProps<typeof SampleSlicRect> = {
    sample: { width: 3, height: 1, annotations: [] },
    collectionId: 'collection-1',
    drawerStrokeColor: 'rgb(0, 0, 255)',
    imageUrl: 'https://example.com/image.png'
};

const selectedAnnotation: AnnotationView = {
    sample_id: 'annotation-1',
    annotation_type: 'segmentation_mask',
    parent_sample_id: 'sample-1',
    annotation_collection_id: 'collection-1',
    annotation_label: { annotation_label_name: 'Car' },
    created_at: new Date(0),
    segmentation_details: { x: 0, y: 0, width: 3, height: 1, segmentation_mask: [0, 1, 2] }
};

const renderReady = async (props: Partial<typeof defaultProps> = {}) => {
    const view = render(SampleSlicRect, { props: { ...defaultProps, ...props } });
    await waitFor(() => expect(mockToolbarContext.slic.status).toBe('ready'));

    return { ...view, rect: view.getByRole('button') };
};

const stroke = async (rect: Element) => {
    await fireEvent.pointerDown(rect, { pointerId: 1 });
    await fireEvent.pointerUp(rect, { pointerId: 1 });
};

// The strokes the component handed to `commit`, in order.
const handedStrokes = () =>
    commitStroke.commit.mock.calls.map(([stroke, handle, targetId]) => ({
        stroke,
        handle,
        targetId
    }));

describe('SampleSlicRect', () => {
    afterEach(() => vi.restoreAllMocks());
    beforeEach(() => {
        vi.clearAllMocks();
        mockAnnotationContext.annotationId = null;
        mockAnnotationContext.lastCreatedAnnotationId = null;
        mockAnnotationContext.isDrawing = false;
        mockAnnotationContext.isOnAnnotationDetailsView = false;
        mockAnnotationContext.isAnnotationLocked = () => false;
        mockToolbarContext.slic.level = 'medium';
        mockToolbarContext.slic.status = 'idle';
        let handleCount = 0;
        commitStroke.begin.mockImplementation(() => ({ handle: ++handleCount }));
        commitStroke.commit.mockReturnValue({ kind: 'applied', annotationId: 'annotation-1' });
        commitStroke.currentMask.mockReturnValue(null);
    });

    it.each([
        ['add', [1, 0, 0]],
        ['remove', [0, 1, 0]]
    ] as const)(
        'hands { tool: "slic", mode: %s, pixels } and the handle of the stroke to the store',
        async (mode, currentMask) => {
            mockAnnotationContext.annotationId = 'annotation-1';
            commitStroke.currentMask.mockImplementation((annotationId: string | null) =>
                annotationId === 'annotation-1' ? new Uint8Array(currentMask) : null
            );
            const { rect } = await renderReady({
                sample: { width: 3, height: 1, annotations: [selectedAnnotation] }
            });

            await stroke(rect);

            expect(handedStrokes()).toEqual([
                {
                    stroke: { tool: 'slic', mode, pixels: new Uint8Array([0, 1, 0]) },
                    handle: { handle: 1 },
                    targetId: 'annotation-1'
                }
            ]);
            expect(mockAnnotationContext.isDrawing).toBe(false);
        }
    );

    it('starts a stroke while the last one saves', async () => {
        commitStroke.commit.mockReturnValue(new Promise(() => {}));
        const { rect } = await renderReady();

        await stroke(rect);
        await stroke(rect);

        expect(handedStrokes().map(({ handle, targetId }) => ({ handle, targetId }))).toEqual([
            { handle: { handle: 1 }, targetId: null },
            { handle: { handle: 2 }, targetId: null }
        ]);
    });

    it('keeps the target of a stroke without a selection when a create selects its annotation mid-stroke', async () => {
        const { rect, rerender } = await renderReady();

        await fireEvent.pointerDown(rect, { pointerId: 1 });
        mockAnnotationContext.annotationId = 'annotation-1';
        mockAnnotationContext.lastCreatedAnnotationId = 'annotation-1';
        await rerender({
            ...defaultProps,
            sample: { width: 3, height: 1, annotations: [selectedAnnotation] }
        });
        await fireEvent.pointerUp(rect, { pointerId: 1 });

        expect(handedStrokes()).toMatchObject([{ handle: { handle: 1 }, targetId: null }]);
    });

    it('cancels a stroke without a selection when the user selects an annotation', async () => {
        const { rect, rerender } = await renderReady({
            sample: { width: 3, height: 1, annotations: [selectedAnnotation] }
        });

        await fireEvent.pointerDown(rect, { pointerId: 1 });
        mockAnnotationContext.annotationId = 'annotation-1';
        await rerender({
            ...defaultProps,
            sample: { width: 3, height: 1, annotations: [selectedAnnotation] }
        });
        await fireEvent.pointerUp(rect, { pointerId: 1 });

        expect(commitStroke.commit).not.toHaveBeenCalled();
        expect(mockAnnotationContext.isDrawing).toBe(false);
    });

    it('starts no stroke on a locked annotation', async () => {
        mockAnnotationContext.annotationId = 'annotation-1';
        mockAnnotationContext.isAnnotationLocked = (id) => id === 'annotation-1';
        const { rect } = await renderReady({
            sample: { width: 3, height: 1, annotations: [selectedAnnotation] }
        });

        await stroke(rect);

        expect(commitStroke.begin).not.toHaveBeenCalled();
        expect(commitStroke.commit).not.toHaveBeenCalled();
    });

    it('cancels a stroke without handing it to the store', async () => {
        const { rect } = await renderReady();
        await fireEvent.pointerDown(rect, { pointerId: 1 });
        await fireEvent.pointerCancel(rect, { pointerId: 1 });
        await fireEvent.pointerUp(rect, { pointerId: 1 });
        expect(commitStroke.commit).not.toHaveBeenCalled();
        expect(mockAnnotationContext.isDrawing).toBe(false);
    });

    it('cancels an open class picker when it unmounts', async () => {
        const { unmount } = await renderReady();
        const picking = useCommitMaskStrokeMock.mock.calls[0][0].requestLabel();

        unmount();

        expect(await picking).toBeNull();
    });

    it('highlights the superpixel under the pointer until the pointer leaves', async () => {
        const { container, rect } = await renderReady();
        // The pointer is on the second of the three superpixels.
        const getHighlight = () => container.querySelector('image[href="data:mask,010"]');
        expect(getHighlight()).not.toBeInTheDocument();

        await fireEvent.pointerMove(rect);
        expect(getHighlight()).toBeInTheDocument();

        await fireEvent.pointerLeave(rect);
        expect(getHighlight()).not.toBeInTheDocument();
    });

    it('gives the class that the user picks in the dialog to the stroke', async () => {
        await renderReady();
        const picking = useCommitMaskStrokeMock.mock.calls[0][0].requestLabel();

        const search = await screen.findByPlaceholderText('Search or create a class...');
        await fireEvent.input(search, { target: { value: 'Bus' } });
        await fireEvent.keyDown(search, { key: 'Enter' });

        expect(await picking).toMatchObject({ label: 'Bus' });
        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    });
});
