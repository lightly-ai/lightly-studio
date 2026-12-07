import { render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import type { PolygonPoint } from '$lib/utils';
import PolygonDrawLayer from './PolygonDrawLayer.svelte';
import { usePolygonDraft } from './usePolygonDraft';

const mocks = vi.hoisted(() => ({
    createAnnotation: vi.fn(),
    trackEvent: vi.fn(),
    context: { isDrawing: false } as { isDrawing: boolean; annotationId?: string | null }
}));

vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1', collection_type: 'images' } }
}));
vi.mock('$lib/hooks', async (importOriginal) => ({
    ...((await importOriginal()) as object),
    usePostHog: () => ({ trackEvent: mocks.trackEvent }),
    useAnnotationLabelContext: () => ({
        context: mocks.context,
        setAnnotationId: vi.fn(),
        setLastCreatedAnnotationId: vi.fn(),
        setIsDrawing: (value: boolean) => {
            mocks.context.isDrawing = value;
        },
        isAnnotationLocked: () => false
    }),
    useStickyClassName: () => ({ current: 'car' }),
    useAnnotationLabels: () => ({
        data: [{ annotation_label_name: 'car', annotation_label_id: 'label-car' }],
        refetch: vi.fn()
    }),
    useCreateLabel: () => ({ createLabel: vi.fn() }),
    useCreateAnnotation: () => ({ createAnnotation: mocks.createAnnotation }),
    useDeleteAnnotation: () => ({ deleteAnnotation: vi.fn() }),
    useCollectionWithChildren: () => ({ refetch: vi.fn() }),
    useGlobalStorage: () => ({ addReversibleAction: vi.fn() })
}));

const P1: PolygonPoint = [10, 10];
const P2: PolygonPoint = [50, 10];
const P3: PolygonPoint = [50, 50];
const SQUARE: PolygonPoint[] = [
    [60, 60],
    [90, 60],
    [90, 90],
    [60, 90]
];

const selectedPolygon = {
    sample_id: 'polygon-1',
    annotation_type: 'polygon',
    polygon_details: { x: 60, y: 60, width: 30, height: 30, polygons: [SQUARE] }
} as AnnotationView;

const createProps = () => ({
    sample: { width: 100, height: 100, annotations: [] },
    sampleId: 'sample-1',
    collectionId: 'collection-1',
    scale: 1,
    drawerStrokeColor: 'rgb(1, 2, 3)',
    annotations: [selectedPolygon],
    save: vi.fn().mockResolvedValue(true),
    refetch: vi.fn(),
    isPanning: false
});

// d3-drag reads `event.view`, which jsdom does not fill in for dispatched events.
const mouse = (
    type: string,
    target: EventTarget,
    [clientX, clientY]: PolygonPoint,
    shiftKey = false
) => {
    const event = new MouseEvent(type, { bubbles: true, button: 0, clientX, clientY, shiftKey });
    Object.defineProperty(event, 'view', { value: window });
    target.dispatchEvent(event);
};

const getRect = () => screen.getByRole('button');
const press = (point: PolygonPoint, shiftKey: boolean) => {
    mouse('mousedown', getRect(), point, shiftKey);
    mouse('mouseup', window, point, shiftKey);
};
const click = (point: PolygonPoint) => press(point, false);
const shiftClick = (point: PolygonPoint) => press(point, true);
const hover = (point: PolygonPoint) => mouse('pointermove', getRect(), point);
const keyDown = (key: string) => new KeyboardEvent('keydown', { key, cancelable: true });
const getVertices = () => get(usePolygonDraft().draft)?.vertices;

const createdPolygon = { sample_id: 'polygon-new', annotation_type: 'polygon' };

describe('PolygonDrawLayer', () => {
    beforeEach(() => {
        mocks.createAnnotation.mockReset().mockResolvedValue(createdPolygon);
        mocks.trackEvent.mockClear();
        mocks.context.isDrawing = false;
        mocks.context.annotationId = null;
    });
    afterEach(() => usePolygonDraft().cancel());

    it('three clicks and Enter close the polygon and show it while it is saved', async () => {
        const { component } = render(PolygonDrawLayer, createProps());

        [P1, P2, P3].forEach(click);
        expect(component.handleKeyDown(keyDown('Enter'))).toBe(true);

        expect(getVertices()).toBeUndefined();
        await vi.waitFor(() =>
            expect(mocks.createAnnotation).toHaveBeenCalledExactlyOnceWith(
                expect.objectContaining({ polygons: [[P1, P2, P3]] })
            )
        );
        expect(screen.getByTestId('pending-polygon')).toBeInTheDocument();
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

    it('a trace closes with one move from its start to the first vertex', async () => {
        render(PolygonDrawLayer, createProps());

        [P1, P2].forEach(click);
        mouse('mousedown', getRect(), P3);
        mouse('mousemove', window, [11, 11]);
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

    describe('adding a part', () => {
        const pressShift = () =>
            window.dispatchEvent(new KeyboardEvent('keydown', { shiftKey: true }));

        beforeEach(() => {
            mocks.context.annotationId = 'polygon-1';
        });

        it('Shift + three clicks + Enter saves the polygon with one more part', async () => {
            const props = createProps();
            const { component } = render(PolygonDrawLayer, props);

            pressShift();
            [P1, P2, P3].forEach(shiftClick);
            component.handleKeyDown(keyDown('Enter'));

            expect(props.save).toHaveBeenCalledExactlyOnceWith({
                annotationId: 'polygon-1',
                previous: [SQUARE],
                next: [SQUARE, [P1, P2, P3]],
                edit: 'add_part'
            });
            expect(mocks.context.annotationId).toBe('polygon-1');
            expect(mocks.trackEvent).not.toHaveBeenCalled();
            await tick();
            expect(mocks.createAnnotation).not.toHaveBeenCalled();
        });

        it('Shift held before the layer mounts adds a part', () => {
            const props = createProps();
            const { component } = render(PolygonDrawLayer, props);

            shiftClick(P1);
            [P2, P3].forEach(click);
            component.handleKeyDown(keyDown('Enter'));

            expect(props.save).toHaveBeenCalledWith(
                expect.objectContaining({ annotationId: 'polygon-1', edit: 'add_part' })
            );
        });

        it('the cursor is copy while Shift is held over a selected polygon', async () => {
            render(PolygonDrawLayer, createProps());

            pressShift();
            await tick();
            expect(getRect().style.cursor).toBe('copy');

            window.dispatchEvent(new KeyboardEvent('keyup', { shiftKey: false }));
            await tick();
            expect(getRect().style.cursor).toBe('crosshair');
        });
    });
});
