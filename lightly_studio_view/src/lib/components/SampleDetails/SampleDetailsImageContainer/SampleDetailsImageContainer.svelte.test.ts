import { fireEvent, render, screen } from '@testing-library/svelte';
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest';
import { flushSync } from 'svelte';
import { get, readable, writable } from 'svelte/store';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { SampleDetailsToolbarContext } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
import {
    useAnnotationCollectionsFilter,
    useCustomLabelColors,
    useGlobalStorage,
    usePendingBoxClass,
    usePolygonSelection
} from '#lib/hooks/index.ts';
import { getColorByLabel, type PolygonParts, type PolygonPoint } from '#lib/utils/index.ts';
import { usePolygonDraft } from '#lib/components/SampleDetails/PolygonDrawLayer/index.ts';
import SampleDetailsImageContainer from './SampleDetailsImageContainer.svelte';
import { SAVE_FEEDBACK_DELAY_MS } from '../saveFeedbackDelay';

const enforceColoringByClassStore = writable(false);
const showAnnotationCardStore = writable(true);
const annotations: AnnotationView[] = ['reference', 'prediction'].map((source) => ({
    sample_id: source,
    parent_sample_id: 'image',
    annotation_collection_id: source,
    annotation_type: 'object_detection',
    annotation_label: { annotation_label_name: 'car' },
    object_detection_details: { x: 1, y: 2, width: 15, height: 16 },
    created_at: new Date()
}));

const { updateAnnotations, createAnnotation, toastError, deleteWithUndo } = vi.hoisted(() => ({
    updateAnnotations: vi.fn(),
    deleteWithUndo: vi.fn(),
    createAnnotation: vi.fn(),
    toastError: vi.fn()
}));

vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: toastError } }));
vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn() }));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1', collection_type: 'images' } }
}));
// The Polygon tool creates annotations with the sticky class.
vi.mock('#lib/hooks/index.ts', async (importOriginal) => ({
    ...((await importOriginal()) as object),
    useStickyClassName: () => ({ current: 'car' }),
    useAnnotationLabels: () => ({
        data: [{ annotation_label_name: 'car', annotation_label_id: 'label-car' }],
        refetch: vi.fn()
    }),
    useAnnotationCollections: () => ({ data: [] }),
    useCreateLabel: () => ({ createLabel: vi.fn() }),
    useCreateAnnotation: () => ({ createAnnotation }),
    useDeleteAnnotation: () => ({ deleteAnnotation: vi.fn() }),
    useCollectionWithChildren: () => ({ refetch: vi.fn() })
}));
vi.mock('#lib/hooks/useUpdateAnnotationsMutation/useUpdateAnnotationsMutation.ts', () => ({
    useUpdateAnnotationsMutation: () => ({ updateAnnotations })
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({ usePostHog: () => ({ trackEvent: vi.fn() }) }));
// The toolbar of Edit mode waits for the superpixel engine.
vi.mock('@lightly-ai/slic', () => ({ getSlicEngine: () => new Promise(() => {}) }));
vi.mock('#lib/hooks/useSettings.ts', () => ({
    useSettings: () => ({
        enforceColoringByClassStore,
        showAnnotationCardStore,
        settingsStore: writable({
            key_hide_annotations: 'v',
            key_toolbar_drag: 'd',
            key_toolbar_polygon: 'p'
        }),
        showAnnotationTextLabelsStore: writable(false),
        showBoundingBoxesForSegmentationStore: writable(true)
    })
}));
vi.mock('#lib/hooks/useAnnotation/useAnnotation.ts', () => ({
    useAnnotation: (getParams: () => { annotationId: string }) => ({
        annotation: { data: annotations.find((a) => a.sample_id === getParams().annotationId) },
        updateAnnotation: vi.fn()
    })
}));
vi.mock('#lib/hooks/useDeleteAnnotationWithUndo/useDeleteAnnotationWithUndo.svelte.ts', () => ({
    useDeleteAnnotationWithUndo: () => ({ deleteWithUndo })
}));
vi.mock('#lib/hooks/useAnnotationLabels/useAnnotationLabels.ts', () => ({
    useAnnotationLabels: () => ({ data: undefined })
}));
vi.mock('#lib/hooks/useAssistedLabelingStatus/index.ts', () => ({
    useAssistedLabelingStatus: () => ({ disabledReason: null })
}));
vi.mock('#lib/components/SampleDetails/SmartSelectOverlay/useSmartSelect.svelte.ts', () => ({
    useSmartSelect: () => ({ clear: vi.fn() })
}));
vi.mock('#lib/components/SampleDetails/FindInstancesOverlay/useFindInstances.svelte.ts', () => ({
    useFindInstances: () => ({ clear: vi.fn() })
}));
vi.mock('#lib/hooks/useLabelingModels/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/hooks/useLabelingModels/index.ts')>()),
    useLabelingModels: () => ({ models: [], isAvailable: false })
}));
vi.mock('#lib/components/SampleDetails/LabelWithModelOverlay/useLabelWithModel.svelte.ts', () => ({
    useLabelWithModel: () => ({ clear: vi.fn() })
}));
// jsdom lacks the SVG matrix operations used to keep labels the same size while zooming.
vi.mock('#lib/components/ZoomableContainer/unscale.ts', () => ({ unscale: vi.fn() }));

// jsdom doesn't implement SVGAnimatedRect, so the d3 zoom transition of the auto-focus on the
// annotation details page crashes when it reads SVGSVGElement.viewBox.baseVal.
Object.defineProperty(SVGSVGElement.prototype, 'viewBox', {
    get() {
        const attr = this.getAttribute('viewBox');
        if (attr) {
            const [x, y, width, height] = attr.split(' ').map(Number);
            return { baseVal: { x, y, width, height } };
        }
        return { baseVal: { x: 0, y: 0, width: 0, height: 0 } };
    },
    configurable: true
});

const defaultProps = {
    sample: { width: 100, height: 100, annotations, sampleId: 'image' },
    collectionId: 'images',
    imageUrl: '/image.jpg',
    hideAnnotationsIds: new Set<string>(),
    isResizable: false,
    isEraser: false,
    selectedAnnotationId: null,
    brushSize: 20,
    annotationType: 'object_detection',
    refetch: vi.fn(),
    toggleAnnotationSelection: vi.fn()
};

describe('SampleDetailsImageContainer', () => {
    beforeEach(() => {
        showAnnotationCardStore.set(true);
        const sources = useAnnotationCollectionsFilter();
        sources.setCollectionIdToName({ reference: 'Reference', prediction: 'Prediction' });
        sources.setSelectedCollectionIds(['reference', 'prediction']);
        // jsdom does not implement the text measurements used to size annotation labels.
        Object.defineProperty(SVGElement.prototype, 'getBBox', {
            configurable: true,
            value: () => ({ x: 0, y: 0, width: 30, height: 12 })
        });
    });
    afterEach(() => {
        Reflect.deleteProperty(SVGElement.prototype, 'getBBox');
        vi.useRealTimers();
    });

    const renderContainer = (annotationLabelContext: Record<string, unknown> = {}) =>
        render(SampleDetailsImageContainer, {
            props: defaultProps,
            context: new Map<string, unknown>([
                ['annotation-label', annotationLabelContext],
                ['sample-details-toolbar-type', { status: 'cursor' }]
            ])
        });

    it('clears the selection on a click outside the annotations, but not on an annotation', async () => {
        const annotationLabelContext = { annotationId: 'reference' };
        const { container } = renderContainer(annotationLabelContext);

        await fireEvent.click(screen.getAllByTestId('annotation_box')[1]);
        expect(annotationLabelContext.annotationId).toBe('reference');

        await fireEvent.click(container.querySelector('img')!);
        expect(annotationLabelContext.annotationId).toBeNull();
    });

    it('colors by class always when class colors are enforced, also with two sources shown', async () => {
        enforceColoringByClassStore.set(true);
        const { rerender } = renderContainer();
        const classColor = getColorByLabel('car', 1).color;
        expect(screen.getAllByTestId('annotation_box')[0]).toHaveAttribute('stroke', classColor);

        await rerender({ ...defaultProps, hideAnnotationsIds: new Set(['prediction']) });
        expect(screen.getByTestId('annotation_box')).toHaveAttribute('stroke', classColor);
        // Source names on boxes follow the visible-source count too.
        expect(screen.queryByTestId('svg-annotation-text')).not.toBeInTheDocument();
    });

    it('brings class colors back when hiding sources leaves one, and source colors when shown again', async () => {
        enforceColoringByClassStore.set(false);
        const { rerender } = renderContainer();
        expect(screen.getAllByTestId('annotation_box')[0]).toHaveAttribute(
            'stroke',
            getColorByLabel('Reference', 1).color
        );
        expect(screen.getAllByTestId('svg-annotation-text')).toHaveLength(2);

        await rerender({ ...defaultProps, hideAnnotationsIds: new Set(['prediction']) });
        expect(screen.getAllByTestId('annotation_box')).toHaveLength(1);
        expect(screen.getByTestId('annotation_box')).toHaveAttribute(
            'stroke',
            getColorByLabel('car', 1).color
        );

        await rerender({ ...defaultProps, hideAnnotationsIds: new Set() });
        expect(screen.getAllByTestId('annotation_box')[0]).toHaveAttribute(
            'stroke',
            getColorByLabel('Reference', 1).color
        );
    });

    it('shows the saving state while the mask edit store stays busy', () => {
        vi.useFakeTimers();
        const isBusy = writable(true);
        render(SampleDetailsImageContainer, {
            props: defaultProps,
            context: new Map<string, unknown>([
                ['annotation-label', {}],
                ['sample-details-toolbar-type', { status: 'cursor' }],
                ['mask-edit-store', readable({ isBusy })]
            ])
        });
        expect(screen.queryByTestId('finish-brush-loading-indicator')).not.toBeInTheDocument();

        vi.advanceTimersByTime(SAVE_FEEDBACK_DELAY_MS);
        flushSync();
        expect(screen.getByTestId('finish-brush-loading-indicator')).toBeInTheDocument();

        isBusy.set(false);
        flushSync();
        expect(screen.queryByTestId('finish-brush-loading-indicator')).not.toBeInTheDocument();
    });

    describe('polygon editing', () => {
        const SQUARE: PolygonParts[number] = [
            [10, 10],
            [30, 10],
            [30, 30],
            [10, 30]
        ];
        const TRIANGLE: PolygonParts[number] = [
            [50, 50],
            [70, 50],
            [70, 70]
        ];
        const MOVED_SQUARE: PolygonParts[number] = [
            [10, 10],
            [40, 15],
            [30, 30],
            [10, 30]
        ];
        const CREATED_AT = new Date();
        // A new object each call, like a refetch.
        const createPolygon = (): AnnotationView => ({
            sample_id: 'polygon-1',
            parent_sample_id: 'image',
            annotation_collection_id: 'reference',
            annotation_type: 'polygon',
            annotation_label: { annotation_label_name: 'car' },
            polygon_details: { x: 10, y: 10, width: 60, height: 60, polygons: [SQUARE, TRIANGLE] },
            created_at: CREATED_AT
        });
        const polygonProps = (selectedAnnotationId: string | null = null) => ({
            ...defaultProps,
            sample: { ...defaultProps.sample, annotations: [createPolygon()] },
            selectedAnnotationId
        });

        const { setIsEditingMode, undo, clearReversibleActions } = useGlobalStorage();
        const { selection } = usePolygonSelection();

        // d3-drag reads `event.view`, which jsdom does not fill in for dispatched events.
        const mouse = (
            type: string,
            target: EventTarget,
            clientX: number,
            clientY: number,
            shiftKey = false
        ) => {
            const event = new MouseEvent(type, {
                bubbles: true,
                button: 0,
                clientX,
                clientY,
                shiftKey
            });
            Object.defineProperty(event, 'view', { value: window });
            target.dispatchEvent(event);
        };
        const drag = (target: Element, from: [number, number], to: [number, number]) => {
            mouse('mousedown', target, ...from);
            mouse('mousemove', window, ...to);
            mouse('mouseup', window, ...to);
        };
        const getHandles = () => screen.queryAllByTestId('polygon-vertex-handle');
        const getHandlePoint = (index: number) =>
            [getHandles()[index].getAttribute('cx'), getHandles()[index].getAttribute('cy')].map(
                Number
            );
        const getLastSavedParts = () => updateAnnotations.mock.lastCall?.[0][0].polygons;
        const waitForSaves = (count: number) =>
            vi.waitFor(() => expect(updateAnnotations).toHaveBeenCalledTimes(count));

        const renderEditor = (props = polygonProps()) => {
            const annotationLabelContext = $state<Record<string, unknown>>({});
            const toolbarContext = $state<SampleDetailsToolbarContext>({
                status: 'cursor',
                brush: { mode: 'brush', size: 20 },
                polygon: { output: 'polygon' },
                slic: { level: 'medium', status: 'idle' }
            });
            const view = render(SampleDetailsImageContainer, {
                props,
                context: new Map<string, unknown>([
                    ['annotation-label', annotationLabelContext],
                    ['sample-details-toolbar-type', toolbarContext]
                ])
            });
            // The toolbar clears the selection when it mounts.
            const select = (annotationId: string | null) => {
                annotationLabelContext.annotationId = annotationId;
                flushSync();
            };
            select('polygon-1');
            return { ...view, annotationLabelContext, toolbarContext, select };
        };

        // jsdom has no layout, so the card needs a screen matrix and a canvas size.
        const mockLayout = () => {
            Object.defineProperty(SVGElement.prototype, 'getScreenCTM', {
                configurable: true,
                value: () => ({ a: 1, d: 1, e: 0, f: 0 })
            });
            Object.defineProperty(SVGSVGElement.prototype, 'getBoundingClientRect', {
                configurable: true,
                value: () => ({ left: 0, top: 0, right: 800, bottom: 600, width: 800, height: 600 })
            });
        };

        beforeEach(() => {
            setIsEditingMode(true);
            updateAnnotations.mockReset();
            updateAnnotations.mockResolvedValue(undefined);
        });
        afterEach(() => {
            setIsEditingMode(false);
            clearReversibleActions();
            useCustomLabelColors().clearCustomColors();
            Reflect.deleteProperty(SVGElement.prototype, 'getScreenCTM');
            Reflect.deleteProperty(SVGSVGElement.prototype, 'getBoundingClientRect');
        });

        it('shows the edit layer instead of the polygon, and the card', () => {
            renderEditor(polygonProps('polygon-1'));

            expect(getHandles()).toHaveLength(7);
            expect(screen.queryAllByTestId('annotation_polygon')).toHaveLength(0);
            expect(screen.getByTestId('annotation-card')).toBeInTheDocument();
        });

        it('keeps the selection without the card when the card setting is off', () => {
            showAnnotationCardStore.set(false);
            renderEditor(polygonProps('polygon-1'));

            expect(getHandles()).toHaveLength(7);
            expect(screen.queryByTestId('annotation-card')).not.toBeInTheDocument();
        });

        it('closes the open card when the card setting is turned off', () => {
            renderEditor(polygonProps('polygon-1'));
            expect(screen.getByTestId('annotation-card')).toBeInTheDocument();

            showAnnotationCardStore.set(false);
            flushSync();

            expect(screen.queryByTestId('annotation-card')).not.toBeInTheDocument();
            expect(getHandles()).toHaveLength(7);
        });

        it('Escape steps up from a vertex when the card setting is off', async () => {
            showAnnotationCardStore.set(false);
            const { annotationLabelContext } = renderEditor();
            mouse('mousedown', getHandles()[1], 30, 10);
            mouse('mouseup', window, 30, 10);
            expect(get(selection)?.selection.level).toBe('vertex');

            expect(await fireEvent.keyDown(window, { key: 'Escape' })).toBe(false);

            expect(get(selection)?.selection.level).toBe('annotation');
            expect(annotationLabelContext.annotationId).toBe('polygon-1');
        });

        it('shows the class picker of a drawn box when the card setting is off', () => {
            showAnnotationCardStore.set(false);
            renderEditor();
            const { requestClass, cancel } = usePendingBoxClass();

            void requestClass({ x: 1, y: 2, width: 15, height: 16 });
            flushSync();

            expect(screen.getByTestId('pending-box-card')).toBeInTheDocument();
            cancel();
        });

        it('a click on a vertex handle keeps the selection', async () => {
            const { container, annotationLabelContext } = renderEditor();

            await fireEvent.click(getHandles()[0]);
            expect(annotationLabelContext.annotationId).toBe('polygon-1');

            await fireEvent.click(container.querySelector('img')!);
            expect(annotationLabelContext.annotationId).toBeNull();
        });

        it('a click on an edge inserts a vertex and keeps the selection', async () => {
            const { annotationLabelContext } = renderEditor();
            const edge = screen.getAllByTestId('polygon-edge-split-target')[0];

            mouse('mousedown', edge, 20, 12);
            mouse('mouseup', window, 20, 12);
            await fireEvent.click(edge);

            await waitForSaves(1);
            expect(getLastSavedParts()).toEqual([
                [SQUARE[0], [20, 10], ...SQUARE.slice(1)],
                TRIANGLE
            ]);
            expect(annotationLabelContext.annotationId).toBe('polygon-1');
        });

        it('a Space pan keeps the vertex selection', () => {
            const { toolbarContext, annotationLabelContext } = renderEditor();
            mouse('mousedown', getHandles()[1], 30, 10);
            mouse('mouseup', window, 30, 10);
            const vertexSelection = get(selection);
            expect(vertexSelection?.selection.level).toBe('vertex');

            toolbarContext.panFrom = 'cursor';
            toolbarContext.status = 'drag';
            flushSync();

            for (const handle of getHandles()) {
                expect(handle).toHaveAttribute('pointer-events', 'none');
            }
            expect(get(selection)).toEqual(vertexSelection);

            toolbarContext.status = 'cursor';
            toolbarContext.panFrom = undefined;
            flushSync();

            expect(annotationLabelContext.annotationId).toBe('polygon-1');
            expect(get(selection)).toEqual(vertexSelection);
        });

        it("scales the other parts' fill by the custom alpha of the class", async () => {
            useCustomLabelColors().setCustomColor('car', 'rgb(0, 0, 255)', 0.5);
            renderEditor();

            mouse('mousedown', screen.getAllByTestId('polygon-part-fill')[0], 20, 20);
            mouse('mouseup', window, 20, 20);

            await vi.waitFor(() =>
                expect(screen.getAllByTestId('polygon-part-fill')[1]).toHaveAttribute(
                    'fill-opacity',
                    '0.075'
                )
            );
        });

        it('deselecting and selecting the polygon again starts at the annotation level', async () => {
            const { select } = renderEditor();
            const fill = screen.getAllByTestId('polygon-part-fill')[0];
            mouse('mousedown', fill, 20, 20);
            mouse('mouseup', window, 20, 20);
            await vi.waitFor(() => expect(getHandles()).toHaveLength(4));

            select(null);
            select('polygon-1');

            expect(getHandles()).toHaveLength(7);
        });

        it('a saved move survives deselect and reselect before the refetch', async () => {
            const { select } = renderEditor();
            drag(getHandles()[1], [30, 10], [40, 15]);
            await waitForSaves(1);

            select(null);
            expect(screen.getAllByTestId('annotation_polygon_part')[0].getAttribute('d')).toContain(
                '40 15'
            );

            select('polygon-1');
            expect(getHandlePoint(1)).toEqual([40, 15]);

            drag(getHandles()[0], [10, 10], [12, 12]);
            await waitForSaves(2);
            expect([getHandlePoint(0), getHandlePoint(1)]).toEqual([
                [12, 12],
                [40, 15]
            ]);
            await undo();
            expect(getLastSavedParts()).toEqual([MOVED_SQUARE, TRIANGLE]);
        });

        it('undo before the refetch shows the previous parts', async () => {
            const { rerender } = renderEditor();
            drag(getHandles()[1], [30, 10], [40, 15]);
            await waitForSaves(1);

            await undo();
            await vi.waitFor(() => expect(getHandlePoint(1)).toEqual([30, 10]));
            // The refetch returns the unchanged server object.
            await rerender(polygonProps());

            expect(getHandlePoint(1)).toEqual([30, 10]);
            drag(getHandles()[0], [10, 10], [12, 12]);
            await waitForSaves(3);
            await undo();
            expect(getLastSavedParts()).toEqual([SQUARE, TRIANGLE]);
        });

        it('Delete on a selected vertex is prevented, Backspace in a text input is not', async () => {
            renderEditor();
            mouse('mousedown', getHandles()[1], 30, 10);
            mouse('mouseup', window, 30, 10);

            expect(await fireEvent.keyDown(window, { key: 'Delete' })).toBe(false);
            await waitForSaves(1);
            expect(getLastSavedParts()).toEqual([[SQUARE[0], SQUARE[2], SQUARE[3]], TRIANGLE]);

            const input = document.body.appendChild(document.createElement('input'));
            expect(await fireEvent.keyDown(input, { key: 'Backspace' })).toBe(true);
            input.remove();
            expect(updateAnnotations).toHaveBeenCalledOnce();
        });

        describe('Polygon tool', () => {
            const { draft, start, addVertex, cancel } = usePolygonDraft();
            const startDraft = (...points: PolygonPoint[]) => {
                start(points[0], 'image', null);
                points.slice(1).forEach(addVertex);
                flushSync();
            };
            const PART: PolygonPoint[] = [
                [60, 60],
                [80, 60],
                [80, 80]
            ];
            const drawPart = () => {
                start(PART[0], 'image', 'polygon-1');
                PART.slice(1).forEach(addVertex);
                flushSync();
            };
            const getDraftVertices = () => get(draft)?.vertices;
            const getDrawRect = (container: Element) =>
                container.querySelector('rect[role="button"]');
            const getCrosshairLines = () => screen.queryAllByTestId('crosshair-line');
            const selectVertex = () => {
                mouse('mousedown', getHandles()[1], 30, 10);
                mouse('mouseup', window, 30, 10);
            };
            const renderPolygonTool = () => {
                const view = renderEditor();
                view.toolbarContext.status = 'polygon';
                flushSync();
                return view;
            };
            const startSpacePan = (toolbarContext: SampleDetailsToolbarContext) => {
                toolbarContext.panFrom = 'polygon';
                toolbarContext.status = 'drag';
                flushSync();
            };

            beforeEach(async () => {
                // d3-drag drops the next click until a timeout after a drag of an earlier test.
                await new Promise((resolve) => setTimeout(resolve));
                createAnnotation.mockReset();
                createAnnotation.mockResolvedValue({
                    sample_id: 'polygon-new',
                    annotation_type: 'polygon'
                });
            });
            afterEach(() => cancel());

            it('selecting a polygon with the selection tool and pressing P keeps it selected', async () => {
                let annotationLabelContext: Record<string, unknown> = {};
                const view = renderEditor({
                    ...polygonProps(),
                    toggleAnnotationSelection: vi.fn((annotationId: string) => {
                        annotationLabelContext.annotationId = annotationId;
                    })
                });
                annotationLabelContext = view.annotationLabelContext;
                view.select(null);

                await fireEvent.click(screen.getByTestId('annotation_polygon'));
                await fireEvent.keyDown(window, { key: 'p' });

                expect(view.toolbarContext.status).toBe('polygon');
                expect(annotationLabelContext.annotationId).toBe('polygon-1');
                expect(getHandles()).toHaveLength(7);
            });

            it('with a selected polygon, shows the draw rect and the vertex handles', () => {
                const { container } = renderPolygonTool();

                expect(getDrawRect(container)).toBeInTheDocument();
                expect(getHandles()).toHaveLength(7);
                expect(getHandles()[0]).toHaveAttribute('pointer-events', 'all');

                startDraft([60, 60]);

                for (const handle of getHandles()) {
                    expect(handle).toHaveAttribute('pointer-events', 'none');
                }
            });

            it('hides the crosshair while the pointer is over the selected polygon', async () => {
                const { container } = renderPolygonTool();
                await fireEvent.mouseMove(getDrawRect(container)!, { clientX: 5, clientY: 5 });
                expect(getCrosshairLines()).toHaveLength(2);

                const editLayerGroup = screen.getByTestId('polygon-edit-layer').parentElement!;
                await fireEvent.pointerEnter(editLayerGroup);
                expect(getCrosshairLines()).toHaveLength(0);

                await fireEvent.pointerLeave(editLayerGroup);
                expect(getCrosshairLines()).toHaveLength(2);
            });

            it('shows the crosshair after the polygon is deselected under the pointer and selected again', async () => {
                const { container, select } = renderPolygonTool();
                await fireEvent.pointerEnter(
                    screen.getByTestId('polygon-edit-layer').parentElement!
                );

                select(null);
                select('polygon-1');
                await fireEvent.mouseMove(getDrawRect(container)!, { clientX: 5, clientY: 5 });

                expect(getCrosshairLines()).toHaveLength(2);
            });

            it('switching to the Drag button cancels the draft', async () => {
                const { toolbarContext } = renderPolygonTool();
                startDraft([60, 60], [80, 60]);

                await fireEvent.click(screen.getByLabelText('Drag'));

                expect(toolbarContext.status).toBe('drag');
                expect(get(draft)).toBeNull();
            });

            it('a Space pan keeps the draw layer and the draft', () => {
                const { container, toolbarContext } = renderPolygonTool();
                startDraft([60, 60], [80, 60]);

                startSpacePan(toolbarContext);

                expect(getDrawRect(container)).toBeInTheDocument();
                expect(getDraftVertices()).toEqual([
                    [60, 60],
                    [80, 60]
                ]);
            });

            it('leaving edit mode cancels the draft', () => {
                renderPolygonTool();
                startDraft([60, 60], [80, 60]);

                setIsEditingMode(false);
                flushSync();

                expect(get(draft)).toBeNull();
            });

            it.each(['Enter', 'Escape'])(
                '%s that ends a part draft keeps the polygon selected and its card open',
                async (key) => {
                    mockLayout();
                    const { rerender, annotationLabelContext, toolbarContext } = renderEditor();
                    // The parent passes the selection of the context to the container.
                    const showSelection = () =>
                        rerender(
                            polygonProps(annotationLabelContext.annotationId as string | null)
                        );
                    // A browser flushes effects between two listeners, but jsdom does not.
                    const flushBetweenListeners = () => flushSync();
                    window.addEventListener('keydown', flushBetweenListeners, true);
                    onTestFinished(() =>
                        window.removeEventListener('keydown', flushBetweenListeners, true)
                    );
                    await showSelection();
                    toolbarContext.status = 'polygon';
                    await vi.waitFor(() =>
                        expect(screen.getByTestId('annotation-card')).toBeVisible()
                    );
                    drawPart();

                    await fireEvent.keyDown(document.body, { key });
                    await showSelection();

                    expect(get(draft)).toBeNull();
                    expect(getHandles()).not.toHaveLength(0);
                    expect(screen.getByTestId('annotation-card')).toBeVisible();
                    expect(screen.queryByPlaceholderText('Pick a class')).toBeNull();
                }
            );

            it('adding a part keeps the polygon selected at the annotation level', async () => {
                const { annotationLabelContext } = renderPolygonTool();
                selectVertex();

                drawPart();
                await fireEvent.keyDown(window, { key: 'Enter' });

                await waitForSaves(1);
                expect(getLastSavedParts()).toEqual([SQUARE, TRIANGLE, PART]);
                expect(annotationLabelContext.annotationId).toBe('polygon-1');
                expect(get(selection)?.selection.level).toBe('annotation');
                expect(getHandles()).toHaveLength(10);
            });

            it('adding a part after a saved vertex move keeps the move while the refetch is pending', async () => {
                renderPolygonTool();
                drag(getHandles()[1], [30, 10], [40, 15]);
                await waitForSaves(1);

                drawPart();
                await fireEvent.keyDown(window, { key: 'Enter' });

                await waitForSaves(2);
                expect(getLastSavedParts()).toEqual([MOVED_SQUARE, TRIANGLE, PART]);
            });

            it('a part whose polygon was deleted is dropped with the toast', async () => {
                toastError.mockClear();
                const { rerender } = renderPolygonTool();
                drawPart();

                await rerender({
                    ...polygonProps(),
                    sample: { ...defaultProps.sample, annotations: [] }
                });
                await fireEvent.keyDown(window, { key: 'Enter' });

                expect(get(draft)).toBeNull();
                expect(toastError).toHaveBeenCalledWith(
                    'The polygon was deleted. Draw the part again.'
                );
                expect(updateAnnotations).not.toHaveBeenCalled();
            });

            it('a part whose polygon is hidden during the draft is added', async () => {
                const { rerender } = renderPolygonTool();
                drawPart();

                await rerender({ ...polygonProps(), hideAnnotationsIds: new Set(['polygon-1']) });
                await fireEvent.keyDown(window, { key: 'Enter' });

                await waitForSaves(1);
                expect(getLastSavedParts()).toEqual([SQUARE, TRIANGLE, PART]);
            });

            it('a part keeps the source color of its polygon when the polygon is hidden', async () => {
                enforceColoringByClassStore.set(false);
                // With boxes of two sources, hiding the polygon keeps the colors by source.
                const props = {
                    ...polygonProps(),
                    sample: {
                        ...defaultProps.sample,
                        annotations: [createPolygon(), ...annotations]
                    }
                };
                const { rerender, toolbarContext } = renderEditor(props);
                toolbarContext.status = 'polygon';
                flushSync();
                drawPart();

                await rerender({ ...props, hideAnnotationsIds: new Set(['polygon-1']) });

                expect(
                    screen.getByTestId('polygon-draft-preview').querySelector('polyline')
                ).toHaveAttribute('stroke', getColorByLabel('Reference', 1).color);
            });

            it('Shift held before the draw layer mounts adds a part on the first mouse down', () => {
                const { container } = renderPolygonTool();

                mouse('mousedown', getDrawRect(container)!, 60, 60, true);
                mouse('mouseup', window, 60, 60, true);

                expect(get(draft)?.addPartTo).toBe('polygon-1');
            });

            it('the add-part target stays visible during a Space pan', () => {
                const { toolbarContext } = renderPolygonTool();
                drawPart();

                startSpacePan(toolbarContext);

                expect(screen.getByTestId('polygon-edit-layer')).toBeInTheDocument();
                const partFills = screen.getAllByTestId('polygon-part-fill');
                expect(partFills).toHaveLength(2);
                for (const partFill of partFills) {
                    expect(partFill).toHaveAttribute('fill-rule', 'evenodd');
                }
            });

            it('Shift held before the draw layer mounts disables the edit layer on the first pointer move', () => {
                renderPolygonTool();
                const fill = screen.getAllByTestId('polygon-part-fill')[0];
                expect(fill).toHaveAttribute('pointer-events', 'all');

                fill.dispatchEvent(
                    new MouseEvent('pointermove', { bubbles: true, shiftKey: true })
                );
                flushSync();

                expect(fill).toHaveAttribute('pointer-events', 'none');
            });

            describe.each([false, true])(
                'with a selected vertex and a draft, during a Space pan: %s',
                (isPanning) => {
                    const renderWithDraft = () => {
                        const view = renderPolygonTool();
                        selectVertex();
                        expect(get(selection)?.selection.level).toBe('vertex');
                        startDraft([60, 60], [80, 60], [80, 80]);
                        if (isPanning) startSpacePan(view.toolbarContext);
                        return view;
                    };

                    it('Backspace removes the last draft vertex, not the selected vertex', async () => {
                        renderWithDraft();

                        expect(await fireEvent.keyDown(window, { key: 'Backspace' })).toBe(false);

                        expect(getDraftVertices()).toEqual([
                            [60, 60],
                            [80, 60]
                        ]);
                        expect(updateAnnotations).not.toHaveBeenCalled();
                        expect(get(selection)?.selection.level).toBe('vertex');
                    });

                    it("Enter closes the draft and doesn't open the class search", async () => {
                        renderWithDraft();

                        await fireEvent.keyDown(window, { key: 'Enter' });

                        expect(get(draft)).toBeNull();
                        await vi.waitFor(() =>
                            expect(createAnnotation).toHaveBeenCalledWith(
                                expect.objectContaining({
                                    polygons: [
                                        [
                                            [60, 60],
                                            [80, 60],
                                            [80, 80]
                                        ]
                                    ]
                                })
                            )
                        );
                        expect(screen.queryByPlaceholderText('Pick a class')).toBeNull();
                    });
                }
            );
        });

        it('the card follows a moved polygon before the refetch', async () => {
            mockLayout();
            renderEditor(polygonProps('polygon-1'));
            const card = screen.getByTestId('annotation-card');
            await vi.waitFor(() => expect(card.style.left).not.toBe('0px'));
            const left = parseFloat(card.style.left);

            drag(screen.getAllByTestId('polygon-part-fill')[0], [20, 20], [30, 20]);
            await waitForSaves(1);

            await vi.waitFor(() => expect(parseFloat(card.style.left)).toBe(left + 10));
        });

        describe('on the annotation details page', () => {
            const INSIDE_SQUARE: PolygonPoint = [20, 20];
            const SQUARE_VERTEX_INDEX = 1;
            const SQUARE_VERTEX = SQUARE[SQUARE_VERTEX_INDEX];
            const SQUARE_HANDLE_COUNT = SQUARE.length;
            const POLYGON_HANDLE_COUNT = SQUARE.length + TRIANGLE.length;

            const renderOnDetailsPage = () => {
                const view = renderEditor();
                view.annotationLabelContext.isOnAnnotationDetailsView = true;
                flushSync();
                return view;
            };
            const selectPart = () => {
                mouse('mousedown', screen.getAllByTestId('polygon-part-fill')[0], ...INSIDE_SQUARE);
                mouse('mouseup', window, ...INSIDE_SQUARE);
            };

            it('Delete on a part of two is prevented and saves the other part', async () => {
                renderOnDetailsPage();
                selectPart();
                await vi.waitFor(() => expect(getHandles()).toHaveLength(SQUARE_HANDLE_COUNT));

                expect(await fireEvent.keyDown(window, { key: 'Delete' })).toBe(false);

                await waitForSaves(1);
                expect(getLastSavedParts()).toEqual([TRIANGLE]);
            });

            it('Delete at the annotation level is left to the delete confirmation', async () => {
                renderOnDetailsPage();
                expect(getHandles()).toHaveLength(POLYGON_HANDLE_COUNT);

                expect(await fireEvent.keyDown(window, { key: 'Delete' })).toBe(true);

                expect(updateAnnotations).not.toHaveBeenCalled();
                expect(deleteWithUndo).not.toHaveBeenCalled();
            });

            it('Escape steps up from a vertex, but not from the annotation level', async () => {
                const { annotationLabelContext } = renderOnDetailsPage();
                mouse('mousedown', getHandles()[SQUARE_VERTEX_INDEX], ...SQUARE_VERTEX);
                mouse('mouseup', window, ...SQUARE_VERTEX);
                expect(get(selection)?.selection.level).toBe('vertex');

                expect(await fireEvent.keyDown(window, { key: 'Escape' })).toBe(false);
                expect(getHandles()).toHaveLength(POLYGON_HANDLE_COUNT);

                expect(await fireEvent.keyDown(window, { key: 'Escape' })).toBe(true);
                expect(annotationLabelContext.annotationId).toBe('polygon-1');
            });
        });
    });
});
