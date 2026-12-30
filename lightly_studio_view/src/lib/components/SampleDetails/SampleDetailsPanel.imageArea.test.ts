import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { createRawSnippet, flushSync, type ComponentProps } from 'svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { afterNavigate } from '$app/navigation';
import { page } from '$app/state';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { usePixelCanvases } from '#lib/testing/mockPixelCanvas.testHelpers.ts';
import SampleDetailsPanel from './SampleDetailsPanel.svelte';
import {
    IMAGE_SIZE,
    SAMPLE_ID,
    box,
    createAnnotation,
    createAnnotationsCache,
    mask
} from './SampleDetailsPanel.imageArea.testHelpers';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn(), onNavigate: vi.fn(), goto: vi.fn() }));
vi.mock('#lib/hooks/usePostHog.ts', () => ({ usePostHog: () => ({ trackEvent: vi.fn() }) }));
// jsdom does not decode images, so the superpixels are a fixed result: one for the whole image.
vi.mock('@lightly-ai/slic', async (importOriginal) => ({
    ...(await importOriginal<typeof import('@lightly-ai/slic')>()),
    getSlicEngine: async () => ({})
}));
vi.mock('#lib/utils/slic.ts', () => ({
    loadSuperpixelsForImage: async () => ({
        segmentation: {
            labels: new Int32Array([0]),
            width: 1,
            height: 1,
            boundaries: new Uint8Array([1]),
            pixelIndexes: new Uint32Array([0]),
            segmentOffsets: new Uint32Array([0, 1]),
            segmentCount: 1
        },
        scaleX: 1,
        scaleY: 1
    })
}));
// jsdom lacks the SVG matrix operations used to keep labels the same size while zooming.
vi.mock('#lib/components/ZoomableContainer/unscale.ts', () => ({ unscale: vi.fn() }));

const COLLECTION_ID = 'collection-1';
const CANVAS_DATA_URL = 'data:image/png;base64,canvas';
// The color of a new annotation before the user picks a class.
const NO_CLASS_COLOR = 'rgb(0, 0, 255)';
const BUS_LABEL_ID = 'label-bus';
const POINTER_POSITION = { clientX: 50, clientY: 50 };
const DRAG_START = 50;
const DRAG_END = 80;

const RESPONSES: Record<string, unknown> = {
    '/annotation_collections': [{ id: 'source-1', name: 'Labels' }],
    '/annotation_labels': [
        {
            dataset_id: 'dataset-1',
            annotation_label_id: BUS_LABEL_ID,
            annotation_label_name: 'Bus'
        }
    ],
    // The answer to the request that creates an annotation.
    '/annotations': createAnnotation('created-1', {
        annotation_type: 'segmentation_mask',
        annotation_label: { annotation_label_name: 'Bus' }
    }),
    '/annotate/status': { unavailable_reason: null },
    '/annotate/models': { models: [], has_loading_models: false },
    // Keeps the default settings.
    '/settings': null
};
const fetchMock: typeof fetch = async (request) => {
    const { pathname } = new URL((request as Request).url);
    const path = Object.keys(RESPONSES).find((suffix) => pathname.endsWith(suffix));
    return Response.json(path ? RESPONSES[path] : []);
};

const readCreatedAnnotations = () =>
    Promise.all(
        vi
            .mocked(fetch)
            .mock.calls.map(([request]) => request as Request)
            .filter(({ method, url }) => method === 'POST' && url.endsWith('/annotations'))
            .map((request) => request.clone().json())
    );

const createProps = (
    annotations: AnnotationView[] = [box]
): ComponentProps<typeof SampleDetailsPanel> => ({
    sampleId: SAMPLE_ID,
    collectionId: COLLECTION_ID,
    sampleURL: '/image.jpg',
    sample: { width: IMAGE_SIZE, height: IMAGE_SIZE, sample_id: SAMPLE_ID, annotations },
    annotationsCache: createAnnotationsCache(annotations),
    refetch: vi.fn(),
    handleEscape: vi.fn(),
    breadcrumb: createRawSnippet(() => ({ render: () => '<div></div>' })),
    sidePanelItem: createRawSnippet(() => ({ render: () => '<div></div>' }))
});

const renderPanel = (props = createProps()) =>
    render(QueryHarness, {
        component: SampleDetailsPanel as unknown as ComponentProps<
            typeof QueryHarness
        >['component'],
        childProps: props as unknown as Record<string, unknown>
    });

// jsdom does not implement the view box, which d3-zoom reads. It stays for the whole file, because
// a zoom animation can still run after its test.
Object.defineProperty(SVGSVGElement.prototype, 'viewBox', {
    configurable: true,
    value: { baseVal: { x: 0, y: 0, width: IMAGE_SIZE, height: IMAGE_SIZE } }
});

// jsdom has no layout. One image pixel is one screen pixel.
const mockLayout = () => {
    const rect = {
        left: 0,
        top: 0,
        right: IMAGE_SIZE,
        bottom: IMAGE_SIZE,
        width: IMAGE_SIZE,
        height: IMAGE_SIZE
    };
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue(rect as DOMRect);
    vi.spyOn(Element.prototype, 'clientWidth', 'get').mockReturnValue(IMAGE_SIZE);
    vi.spyOn(Element.prototype, 'clientHeight', 'get').mockReturnValue(IMAGE_SIZE);
    Object.defineProperty(SVGElement.prototype, 'getBBox', {
        configurable: true,
        value: () => ({ x: 0, y: 0, width: 30, height: 12 })
    });
};

const navigate = () => {
    for (const [callback] of vi.mocked(afterNavigate).mock.calls) {
        callback({} as Parameters<typeof callback>[0]);
    }
    flushSync();
};
const selectTool = async (label: string) => {
    const button = await screen.findByLabelText(label);
    await waitFor(() => expect(button).toBeEnabled());
    await fireEvent.click(button);
};
const getAnnotation = (annotationId: string) =>
    screen
        .getAllByTestId('selectable-svg-group')
        .find((group) => group.dataset.groupId === annotationId)!;
const getImageArea = () => getAnnotation('box-1').closest('svg')!;
// The boxes of the annotations have rects of their own.
const getDrawRect = () =>
    [...getImageArea().querySelectorAll('rect[role="button"]')].find(
        (rect) => !rect.closest('[data-testid="selectable-svg-group"]')
    )!;
const getBrushCursor = () => getImageArea().querySelector('circle');
const waitForSuperpixels = () =>
    waitFor(() =>
        expect(getImageArea().querySelector('image')).toHaveAttribute('href', CANVAS_DATA_URL)
    );
const isCardOpen = () => screen.queryByTestId('annotation-card') !== null;

// d3-drag reads `event.view`, which jsdom does not fill in for dispatched events.
const dispatchMouse = (type: string, target: EventTarget, position: number) => {
    const event = new MouseEvent(type, { bubbles: true, clientX: position, clientY: position });
    Object.defineProperty(event, 'view', { value: window });
    target.dispatchEvent(event);
};

describe('SampleDetailsPanel image area', () => {
    const { setIsEditingMode, clearSelectedSamples, lastAnnotationLabel } = useGlobalStorage();

    beforeEach(async () => {
        // d3-drag drops the next click until a timeout after a drag of an earlier test.
        await new Promise((resolve) => setTimeout(resolve));
        vi.mocked(afterNavigate).mockClear();
        vi.spyOn(globalThis, 'fetch').mockImplementation(fetchMock);
        page.params = { dataset_id: 'dataset-1', collection_type: 'image' };
        mockLayout();
        usePixelCanvases();
        vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue(CANVAS_DATA_URL);
        setIsEditingMode(true);
    });
    afterEach(() => {
        setIsEditingMode(false);
        clearSelectedSamples(COLLECTION_ID);
        lastAnnotationLabel.set({});
        Reflect.deleteProperty(SVGElement.prototype, 'getBBox');
        vi.restoreAllMocks();
    });

    describe('tools', () => {
        it('shows a blue cursor for the brush without a class, and a white one for the eraser', async () => {
            renderPanel();
            await selectTool('Mask brush');
            await fireEvent.pointerMove(getDrawRect(), POINTER_POSITION);

            expect(screen.getByTestId('brush-tool-popup')).toBeInTheDocument();
            expect(getBrushCursor()).toHaveAttribute('stroke', NO_CLASS_COLOR);

            await fireEvent.click(screen.getByLabelText('Eraser mode'));

            expect(screen.getByTestId('brush-tool-popup')).toBeInTheDocument();
            expect(getBrushCursor()).toHaveAttribute('stroke', 'white');
        });

        it('outlines the superpixels with the superpixel brush', async () => {
            renderPanel();
            await selectTool('Superpixel brush');

            expect(screen.getByTestId('slic-tool-popup')).toBeInTheDocument();
            await waitForSuperpixels();
        });

        it('saves a superpixel stroke with the class that the user picks', async () => {
            renderPanel();
            await selectTool('Superpixel brush');
            await waitForSuperpixels();

            await fireEvent.pointerDown(getDrawRect(), POINTER_POSITION);
            await fireEvent.pointerUp(getDrawRect(), POINTER_POSITION);
            const search = await screen.findByPlaceholderText('Search or create a class...');
            await fireEvent.input(search, { target: { value: 'Bus' } });
            await fireEvent.keyDown(search, { key: 'Enter' });

            await waitFor(async () =>
                expect(await readCreatedAnnotations()).toMatchObject([
                    { annotation_type: 'segmentation_mask', annotation_label_id: BUS_LABEL_ID }
                ])
            );
            expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
        });

        it('asks for the class of a box drawn with the box tool', async () => {
            renderPanel();
            await selectTool('Bounding Box Tool');

            dispatchMouse('mousedown', getDrawRect(), DRAG_START);
            dispatchMouse('mousemove', window, DRAG_END);
            dispatchMouse('mouseup', window, DRAG_END);

            expect(await screen.findByTestId('pending-box-card')).toBeInTheDocument();
        });

        it('shows the pop-up of an assisted labeling tool', async () => {
            renderPanel();
            await selectTool('Select object');

            expect(
                screen.getByText('Click an object or drag a box around it.')
            ).toBeInTheDocument();
        });

        it('closes the brush when the annotation details page moves from a mask to a box', async () => {
            const detailsProps = (annotation: AnnotationView) => ({
                ...createProps([annotation]),
                isOnAnnotationDetailsView: true
            });
            const { rerender } = renderPanel(detailsProps(mask));
            await selectTool('Mask brush');
            expect(screen.getByTestId('brush-tool-popup')).toBeInTheDocument();

            await rerender({ childProps: detailsProps(box) });

            expect(screen.queryByTestId('brush-tool-popup')).not.toBeInTheDocument();
            expect(screen.queryByLabelText('Mask brush')).not.toBeInTheDocument();
        });
    });

    describe('selection', () => {
        it('selects an annotation on a click and deselects it on the next one', async () => {
            renderPanel();

            await fireEvent.click(getAnnotation('box-1'));
            expect(isCardOpen()).toBe(true);

            await fireEvent.click(getAnnotation('box-1'));
            expect(isCardOpen()).toBe(false);
        });

        it('switches to the brush when the user selects a mask', async () => {
            renderPanel(createProps([box, mask]));

            await fireEvent.click(getAnnotation('mask-1'));

            expect(isCardOpen()).toBe(true);
            expect(screen.getByTestId('brush-tool-popup')).toBeInTheDocument();
        });

        it('ignores a click on an annotation during a Space pan', async () => {
            renderPanel();

            await fireEvent.keyDown(window, { key: ' ' });
            await fireEvent.click(getAnnotation('box-1'));
            expect(isCardOpen()).toBe(false);

            await fireEvent.keyUp(window, { key: ' ' });
            await fireEvent.click(getAnnotation('box-1'));
            expect(isCardOpen()).toBe(true);
        });

        it('ignores a click on an annotation with the Drag tool', async () => {
            renderPanel();
            await selectTool('Drag');

            await fireEvent.click(getAnnotation('box-1'));

            expect(isCardOpen()).toBe(false);
        });

        it('selects and deselects the sample with the checkbox', async () => {
            renderPanel();
            const { getSelectedSampleIds } = useGlobalStorage();
            const checkbox = screen.getByRole('checkbox');
            expect(checkbox).not.toBeChecked();

            await fireEvent.click(checkbox);
            expect(checkbox).toBeChecked();
            expect(get(getSelectedSampleIds(COLLECTION_ID))).toEqual(new Set([SAMPLE_ID]));

            await fireEvent.click(checkbox);
            expect(checkbox).not.toBeChecked();
            expect(get(getSelectedSampleIds(COLLECTION_ID))).toEqual(new Set());
        });
    });

    describe('view', () => {
        it('zooms in and out with the buttons and back with Reset', async () => {
            renderPanel();
            const zoomScale = screen.getByTestId('zoom-scale');
            expect(zoomScale).toHaveTextContent('100%');

            await fireEvent.click(screen.getByLabelText('zoom in'));
            await waitFor(() => expect(zoomScale).toHaveTextContent('150%'));

            await fireEvent.click(screen.getByText('Reset'));
            await waitFor(() => expect(zoomScale).toHaveTextContent('100%'));

            await fireEvent.click(screen.getByLabelText('zoom out'));
            await waitFor(() => expect(zoomScale).toHaveTextContent('75%'));
        });

        it('resets the zoom and the selection after a navigation', async () => {
            renderPanel();
            await fireEvent.click(getAnnotation('box-1'));
            await fireEvent.wheel(getImageArea(), { deltaY: -100 });
            expect(screen.getByTestId('zoom-scale')).not.toHaveTextContent('100%');

            navigate();

            expect(screen.getByTestId('zoom-scale')).toHaveTextContent('100%');
            expect(isCardOpen()).toBe(false);
        });

        describe('hide annotations', () => {
            // jsdom does not load Tailwind, so the class needs its style for toBeVisible.
            const style = document.createElement('style');
            style.textContent = '.invisible { visibility: hidden; }';

            beforeEach(() => document.head.append(style));
            afterEach(() => style.remove());

            it('hides the annotations only while the key is held', async () => {
                renderPanel();
                expect(getAnnotation('box-1')).toBeVisible();

                await fireEvent.keyDown(window, { key: 'v' });
                expect(getAnnotation('box-1')).not.toBeVisible();

                await fireEvent.keyUp(window, { key: 'v' });
                expect(getAnnotation('box-1')).toBeVisible();
            });

            it('keeps the annotations for another key and for a key typed in a field', async () => {
                const { container } = renderPanel();
                const input = container.appendChild(document.createElement('input'));

                await fireEvent.keyDown(window, { key: 'q' });
                await fireEvent.keyDown(input, { key: 'v' });

                expect(getAnnotation('box-1')).toBeVisible();
            });
        });
    });
});
