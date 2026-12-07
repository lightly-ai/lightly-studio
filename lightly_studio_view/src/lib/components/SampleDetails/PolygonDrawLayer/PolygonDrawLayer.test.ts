import { render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { usePendingBoxClass } from '$lib/hooks';
import type { PolygonPoint } from '$lib/utils';
import PolygonDrawLayer from './PolygonDrawLayer.svelte';
import { usePolygonDraft } from './usePolygonDraft';

const mocks = vi.hoisted(() => ({
    createAnnotation: vi.fn(),
    trackEvent: vi.fn(),
    setAnnotationId: vi.fn(),
    setLastCreatedAnnotationId: vi.fn(),
    addReversibleAction: vi.fn(),
    toastError: vi.fn(),
    context: { isDrawing: false } as { isDrawing: boolean },
    stickyClass: { current: 'car' as string | undefined }
}));

vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: mocks.toastError } }));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1', collection_type: 'images' } }
}));
vi.mock('$lib/hooks', async (importOriginal) => ({
    ...((await importOriginal()) as object),
    usePostHog: () => ({ trackEvent: mocks.trackEvent }),
    useAnnotationLabelContext: () => ({
        context: mocks.context,
        setAnnotationId: mocks.setAnnotationId,
        setLastCreatedAnnotationId: mocks.setLastCreatedAnnotationId,
        setIsDrawing: (value: boolean) => {
            mocks.context.isDrawing = value;
        }
    }),
    useStickyClassName: () => mocks.stickyClass,
    useAnnotationLabels: () => ({
        data: [{ annotation_label_name: 'car', annotation_label_id: 'label-car' }],
        refetch: vi.fn()
    }),
    useCreateLabel: () => ({ createLabel: vi.fn() }),
    useCreateAnnotation: () => ({ createAnnotation: mocks.createAnnotation }),
    useDeleteAnnotation: () => ({ deleteAnnotation: vi.fn() }),
    useCollectionWithChildren: () => ({ refetch: vi.fn() }),
    useGlobalStorage: () => ({ addReversibleAction: mocks.addReversibleAction })
}));

const P1: PolygonPoint = [10, 10];
const P2: PolygonPoint = [50, 10];
const P3: PolygonPoint = [50, 50];

const createProps = () => ({
    sample: { width: 100, height: 100, annotations: [] },
    sampleId: 'sample-1',
    collectionId: 'collection-1',
    scale: 1,
    drawerStrokeColor: 'rgb(1, 2, 3)',
    refetch: vi.fn(),
    isPanning: false
});

// d3-drag reads `event.view`, which jsdom does not fill in for dispatched events.
const mouse = (type: string, target: EventTarget, [clientX, clientY]: PolygonPoint) => {
    const event = new MouseEvent(type, { bubbles: true, button: 0, clientX, clientY });
    Object.defineProperty(event, 'view', { value: window });
    target.dispatchEvent(event);
};

const getRect = () => screen.getByRole('button');
const click = (point: PolygonPoint) => {
    mouse('mousedown', getRect(), point);
    mouse('mouseup', window, point);
};
const hover = (point: PolygonPoint) => mouse('pointermove', getRect(), point);
const keyDown = (key: string) => new KeyboardEvent('keydown', { key, cancelable: true });
const getVertices = () => get(usePolygonDraft().draft)?.vertices;

const createdPolygon = { sample_id: 'polygon-new', annotation_type: 'polygon' };

describe('PolygonDrawLayer', () => {
    beforeEach(() => {
        mocks.createAnnotation.mockReset().mockResolvedValue(createdPolygon);
        mocks.trackEvent.mockClear();
        mocks.setAnnotationId.mockClear();
        mocks.setLastCreatedAnnotationId.mockClear();
        mocks.addReversibleAction.mockClear();
        mocks.toastError.mockClear();
        mocks.context.isDrawing = false;
        mocks.stickyClass.current = 'car';
    });
    afterEach(() => {
        usePolygonDraft().cancel();
        usePendingBoxClass().cancel();
    });

    it('three clicks and Enter create one polygon with the sticky class', async () => {
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        expect(component.handleKeyDown(keyDown('Enter'))).toBe(true);

        expect(getVertices()).toBeUndefined();
        await vi.waitFor(() =>
            expect(mocks.createAnnotation).toHaveBeenCalledWith({
                parent_sample_id: 'sample-1',
                annotation_type: 'polygon',
                annotation_label_id: 'label-car',
                annotation_collection_name: undefined,
                polygons: [[P1, P2, P3]]
            })
        );
        expect(mocks.createAnnotation).toHaveBeenCalledTimes(1);
        await vi.waitFor(() => expect(mocks.setAnnotationId).toHaveBeenCalledWith('polygon-new'));
        expect(mocks.setLastCreatedAnnotationId).toHaveBeenCalledWith('polygon-new');
        expect(mocks.addReversibleAction).toHaveBeenCalledOnce();
    });

    it('shows the polygon and a pending change while it is saved', async () => {
        let finishCreate: (annotation: typeof createdPolygon) => void = () => {};
        mocks.createAnnotation.mockReturnValue(
            new Promise((resolve) => {
                finishCreate = resolve;
            })
        );
        const onCreatePendingChange = vi.fn();
        const { component } = render(PolygonDrawLayer, {
            ...createProps(),
            onCreatePendingChange
        });

        [P1, P2, P3].forEach(click);
        component.handleKeyDown(keyDown('Enter'));

        await vi.waitFor(() => expect(screen.getByTestId('pending-polygon')).toBeInTheDocument());
        await vi.waitFor(() =>
            expect(onCreatePendingChange).toHaveBeenLastCalledWith(
                expect.objectContaining({ isPending: true })
            )
        );
        finishCreate(createdPolygon);
        await vi.waitFor(() =>
            expect(onCreatePendingChange).toHaveBeenLastCalledWith(
                expect.objectContaining({ isPending: false })
            )
        );
    });

    it('a failed save removes the polygon and shows an error', async () => {
        const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {});
        mocks.createAnnotation.mockRejectedValue(new Error('network'));
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        component.handleKeyDown(keyDown('Enter'));

        await vi.waitFor(() =>
            expect(mocks.toastError).toHaveBeenCalledWith(
                'Failed to create annotation. Please try again.'
            )
        );
        expect(screen.queryByTestId('pending-polygon')).toBeNull();
        expect(mocks.addReversibleAction).not.toHaveBeenCalled();
        consoleError.mockRestore();
    });

    it('a click on the first vertex closes the polygon', async () => {
        render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        await tick();
        expect(screen.getByTestId('polygon-draft-preview')).toHaveAttribute(
            'pointer-events',
            'none'
        );
        click([12, 11]);

        await vi.waitFor(() =>
            expect(mocks.createAnnotation).toHaveBeenCalledWith(
                expect.objectContaining({ polygons: [[P1, P2, P3]] })
            )
        );
    });

    it('a drag traces a vertex every 12 screen pixels', () => {
        render(PolygonDrawLayer, { ...createProps(), scale: 2 });

        mouse('mousedown', getRect(), [10, 10]);
        [13, 16, 20, 22].forEach((x) => mouse('mousemove', window, [x, 10]));
        mouse('mouseup', window, [22, 10]);

        expect(getVertices()).toEqual([
            [10, 10],
            [16, 10],
            [22, 10]
        ]);
    });

    it('a trace that ends back on the first vertex closes the polygon', async () => {
        render(PolygonDrawLayer, createProps());

        mouse('mousedown', getRect(), P1);
        [P2, P3, [11, 11] as PolygonPoint].forEach((point) => mouse('mousemove', window, point));
        mouse('mouseup', window, [11, 11]);

        expect(getVertices()).toBeUndefined();
        await vi.waitFor(() =>
            expect(mocks.createAnnotation).toHaveBeenCalledWith(
                expect.objectContaining({ polygons: [[P1, P2, P3]] })
            )
        );
    });

    it('Enter with two vertices does nothing', async () => {
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2].forEach(click);
        expect(component.handleKeyDown(keyDown('Enter'))).toBe(true);

        expect(getVertices()).toEqual([P1, P2]);
        await tick();
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
    });

    it('Backspace removes the last vertex', () => {
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2].forEach(click);

        expect(component.handleKeyDown(keyDown('Backspace'))).toBe(true);
        expect(getVertices()).toEqual([P1]);
    });

    it('Esc cancels the draft', () => {
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2].forEach(click);

        expect(component.handleKeyDown(keyDown('Escape'))).toBe(true);
        expect(getVertices()).toBeUndefined();
    });

    it('Delete with a draft is used and changes nothing', () => {
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2].forEach(click);

        expect(component.handleKeyDown(keyDown('Delete'))).toBe(true);
        expect(getVertices()).toEqual([P1, P2]);
    });

    it('keys without a draft are not used', () => {
        const { component } = render(PolygonDrawLayer, createProps());

        ['Enter', 'Backspace', 'Escape', 'Delete'].forEach((key) =>
            expect(component.handleKeyDown(keyDown(key))).toBe(false)
        );
    });

    it('without a sticky class the polygon waits for a class picked at its box', async () => {
        mocks.stickyClass.current = undefined;
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        component.handleKeyDown(keyDown('Enter'));

        const { request, resolve } = usePendingBoxClass();
        await vi.waitFor(() =>
            expect(get(request)?.bbox).toEqual({ x: 10, y: 10, width: 40, height: 40 })
        );
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
        resolve('car');
        await vi.waitFor(() =>
            expect(mocks.createAnnotation).toHaveBeenCalledWith(
                expect.objectContaining({
                    annotation_label_id: 'label-car',
                    polygons: [[P1, P2, P3]]
                })
            )
        );
    });

    it('fires annotation_draw_started once per polygon', () => {
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        expect(mocks.trackEvent).toHaveBeenCalledTimes(1);
        expect(mocks.trackEvent).toHaveBeenCalledWith('annotation_draw_started', {
            collection_id: 'collection-1',
            tool: 'polygon',
            parent_sample_type: 'images'
        });

        component.handleKeyDown(keyDown('Enter'));
        click(P1);
        expect(mocks.trackEvent).toHaveBeenCalledTimes(2);
    });

    it('the first vertex turns white when a click would close', async () => {
        render(PolygonDrawLayer, createProps());
        const firstVertexFill = () =>
            screen.getAllByTestId('polygon-draft-vertex')[0].getAttribute('fill');

        [P1, P2, P3].forEach(click);
        hover([80, 80]);
        await tick();
        expect(firstVertexFill()).toBe('rgb(1, 2, 3)');
        expect(getRect().style.cursor).toBe('crosshair');

        hover([12, 11]);
        await tick();
        expect(firstVertexFill()).toBe('white');
        expect(getRect().style.cursor).toBe('pointer');
    });

    it('a vertex placed outside the image is clamped', () => {
        render(PolygonDrawLayer, createProps());

        click([150, -20]);

        expect(getVertices()).toEqual([[100, 0]]);
    });

    it('unmounting cancels the draft and sets isDrawing to false', async () => {
        const { unmount } = render(PolygonDrawLayer, createProps());

        click(P1);
        await tick();
        expect(mocks.context.isDrawing).toBe(true);
        unmount();

        expect(getVertices()).toBeUndefined();
        expect(mocks.context.isDrawing).toBe(false);
    });

    it('a sample change cancels the draft', async () => {
        const { rerender } = render(PolygonDrawLayer, createProps());

        click(P1);
        await rerender({ sampleId: 'sample-2' });

        expect(get(usePolygonDraft().draft)).toBeNull();
    });

    it('while panning, the draft stays and pointer input is ignored', async () => {
        const { rerender } = render(PolygonDrawLayer, createProps());

        [P1, P2].forEach(click);
        await rerender({ isPanning: true });

        expect(getVertices()).toEqual([P1, P2]);
        expect(mocks.context.isDrawing).toBe(true);
        expect(getRect()).toHaveAttribute('pointer-events', 'none');
    });

    it('a pan that starts during a trace ends the trace', async () => {
        const { rerender } = render(PolygonDrawLayer, createProps());

        mouse('mousedown', getRect(), P1);
        mouse('mousemove', window, P2);
        await rerender({ isPanning: true });
        [P3, [11, 11] as PolygonPoint].forEach((point) => mouse('mousemove', window, point));
        mouse('mouseup', window, [11, 11]);

        expect(getVertices()).toEqual([P1, P2]);
    });

    // A rerender drops the unbound interaction rect, so this test starts in a pan.
    it('a click during a pan places no vertex', () => {
        render(PolygonDrawLayer, { ...createProps(), isPanning: true });

        click(P1);

        expect(getVertices()).toBeUndefined();
    });

    it('a sample change cancels the class request', async () => {
        mocks.stickyClass.current = undefined;
        const { component, rerender } = render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        component.handleKeyDown(keyDown('Enter'));
        const { request } = usePendingBoxClass();
        await vi.waitFor(() => expect(get(request)).not.toBeNull());
        await rerender({ sampleId: 'sample-2' });

        expect(get(request)).toBeNull();
        await tick();
        expect(mocks.createAnnotation).not.toHaveBeenCalled();
    });

    it('a polygon created after the sample changed is not selected', async () => {
        let finishCreate: (annotation: typeof createdPolygon) => void = () => {};
        mocks.createAnnotation.mockReturnValue(
            new Promise((resolve) => {
                finishCreate = resolve;
            })
        );
        const { component, rerender } = render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        component.handleKeyDown(keyDown('Enter'));
        await vi.waitFor(() => expect(mocks.createAnnotation).toHaveBeenCalled());
        await rerender({ sampleId: 'sample-2' });
        finishCreate(createdPolygon);
        await new Promise((resolve) => setTimeout(resolve, 0));

        expect(mocks.setAnnotationId).not.toHaveBeenCalledWith('polygon-new');
    });
});
