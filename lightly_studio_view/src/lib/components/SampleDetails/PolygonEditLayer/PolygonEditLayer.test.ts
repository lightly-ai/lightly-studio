import { render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '$lib/api/lightly_studio_local';
import { usePolygonSelection } from '$lib/hooks';
import { getColorByLabel, type PolygonParts } from '$lib/utils';
import PolygonEditLayer from './PolygonEditLayer.svelte';

const { setIsMovingAnnotation, labelContext, setAnnotationId, deleteWithUndo } = vi.hoisted(() => {
    const labelContext: { annotationId: string | null } = { annotationId: 'polygon-1' };
    return {
        setIsMovingAnnotation: vi.fn(),
        labelContext,
        setAnnotationId: vi.fn((id: string | null) => {
            labelContext.annotationId = id;
        }),
        deleteWithUndo: vi.fn()
    };
});

vi.mock('$lib/contexts/SampleDetailsAnnotation.svelte', () => ({
    useAnnotationLabelContext: () => ({
        context: labelContext,
        setIsMovingAnnotation,
        setAnnotationId
    })
}));
vi.mock('$lib/hooks/useDeleteAnnotationWithUndo/useDeleteAnnotationWithUndo.svelte', () => ({
    useDeleteAnnotationWithUndo: () => ({ deleteWithUndo })
}));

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

const createAnnotation = (parts: PolygonParts) =>
    ({
        sample_id: 'polygon-1',
        annotation_type: 'polygon',
        annotation_label: { annotation_label_name: 'car' },
        polygon_details: { x: 0, y: 0, width: 0, height: 0, polygons: parts }
    }) as unknown as AnnotationView;

const createProps = (parts: PolygonParts = [SQUARE, TRIANGLE]) => ({
    annotation: createAnnotation(parts),
    collectionId: 'images',
    scale: 1,
    bounds: { width: 100, height: 100 },
    colorStroke: 'rgb(1, 2, 3)',
    colorFill: 'rgba(1, 2, 3, 0.4)',
    colorText: getColorByLabel('car', 1),
    save: vi.fn(),
    refetch: vi.fn(),
    isInteractive: true,
    showLabel: false
});

// d3-drag reads `event.view`, which jsdom does not fill in for dispatched events.
const mouse = (type: string, target: EventTarget, clientX = 0, clientY = 0) => {
    const event = new MouseEvent(type, { bubbles: true, button: 0, clientX, clientY });
    Object.defineProperty(event, 'view', { value: window });
    target.dispatchEvent(event);
};

const click = (target: EventTarget) => {
    mouse('mousedown', target, 20, 20);
    mouse('mouseup', window, 20, 20);
};

// d3-drag reads only the identifier and the client position of each changed touch.
const touch = (type: string, target: EventTarget, clientX: number, clientY: number) => {
    const event = new Event(type, { bubbles: true, cancelable: true });
    Object.defineProperty(event, 'changedTouches', {
        value: [{ identifier: 1, clientX, clientY }]
    });
    Object.defineProperty(event, 'view', { value: window });
    target.dispatchEvent(event);
};

const getFills = () => screen.getAllByTestId('polygon-part-fill');
const getHandles = () => screen.getAllByTestId('polygon-vertex-handle');
const getEdges = () => screen.getAllByTestId('polygon-edge-split-target');
const keyDown = (key: string, options: KeyboardEventInit = {}) =>
    new KeyboardEvent('keydown', { key, cancelable: true, ...options });
const { selection, set, clear } = usePolygonSelection();

describe('PolygonEditLayer', () => {
    beforeEach(() => {
        clear();
        setIsMovingAnnotation.mockClear();
        setAnnotationId.mockClear();
        labelContext.annotationId = 'polygon-1';
        deleteWithUndo.mockReset();
        deleteWithUndo.mockResolvedValue(true);
        // jsdom does not implement SVG text measurements used to size the annotation label.
        Object.defineProperty(SVGElement.prototype, 'getBBox', {
            configurable: true,
            value: () => ({ x: 0, y: 0, width: 30, height: 12 })
        });
    });
    afterEach(() => {
        Reflect.deleteProperty(SVGElement.prototype, 'getBBox');
        Reflect.deleteProperty(navigator, 'maxTouchPoints');
    });

    it('shows a handle for every vertex at the annotation level', () => {
        render(PolygonEditLayer, createProps());

        expect(getHandles()).toHaveLength(7);
        expect(getFills().map((fill) => fill.getAttribute('fill-opacity'))).toEqual(['0', '0']);
    });

    it('marks the layer with the label and the id of the annotation', () => {
        render(PolygonEditLayer, createProps());

        const layer = screen.getByTestId('polygon-edit-layer');
        expect(layer).toHaveAttribute('data-annotation-label', 'car');
        expect(layer).toHaveAttribute('data-annotation-id', 'polygon-1');
    });

    it("a click on a part of a two-part polygon selects the part and restores the other part's fill", async () => {
        render(PolygonEditLayer, createProps());

        click(getFills()[0]);

        await vi.waitFor(() => expect(getHandles()).toHaveLength(4));
        expect(getFills().map((fill) => fill.getAttribute('fill-opacity'))).toEqual(['0', '0.15']);
        expect(get(selection)).toEqual({
            annotationId: 'polygon-1',
            selection: { level: 'part', partIndex: 0 }
        });
    });

    it('scales the fill of the other parts by the custom alpha of the class', async () => {
        render(PolygonEditLayer, { ...createProps(), customAlpha: 0.5 });

        click(getFills()[0]);

        await vi.waitFor(() =>
            expect(getFills().map((fill) => fill.getAttribute('fill-opacity'))).toEqual([
                '0',
                '0.075'
            ])
        );
    });

    it('a drag saves the moved parts with the parts before it as previous', () => {
        const props = createProps();
        render(PolygonEditLayer, props);

        mouse('mousedown', getHandles()[1], 30, 10);
        expect(get(selection)?.selection).toEqual({
            level: 'vertex',
            partIndex: 0,
            vertexIndex: 1,
            fromPart: false
        });
        mouse('mousemove', window, 40, 15);
        mouse('mouseup', window, 40, 15);

        expect(props.save).toHaveBeenCalledWith({
            annotationId: 'polygon-1',
            previous: [SQUARE, TRIANGLE],
            next: [
                [
                    [10, 10],
                    [40, 15],
                    [30, 30],
                    [10, 30]
                ],
                TRIANGLE
            ],
            edit: 'move_vertex'
        });
    });

    it('a fill drag at the annotation level moves the whole polygon', () => {
        const props = createProps();
        render(PolygonEditLayer, props);

        mouse('mousedown', getFills()[0], 20, 20);
        mouse('mousemove', window, 25, 25);
        mouse('mouseup', window, 25, 25);

        expect(props.save).toHaveBeenCalledWith({
            annotationId: 'polygon-1',
            previous: [SQUARE, TRIANGLE],
            next: [
                [
                    [15, 15],
                    [35, 15],
                    [35, 35],
                    [15, 35]
                ],
                [
                    [55, 55],
                    [75, 55],
                    [75, 75]
                ]
            ],
            edit: 'move_polygon'
        });
    });

    it('a click on another part at the part level selects that part', () => {
        set('polygon-1', { level: 'part', partIndex: 0 });
        render(PolygonEditLayer, createProps());

        click(getFills()[1]);

        expect(get(selection)?.selection).toEqual({ level: 'part', partIndex: 1 });
    });

    it('a fill drag on another part at the part level selects and moves only that part', () => {
        set('polygon-1', { level: 'part', partIndex: 0 });
        const props = createProps();
        render(PolygonEditLayer, props);

        mouse('mousedown', getFills()[1], 60, 55);
        mouse('mousemove', window, 65, 60);
        mouse('mouseup', window, 65, 60);

        expect(props.save).toHaveBeenCalledWith({
            annotationId: 'polygon-1',
            previous: [SQUARE, TRIANGLE],
            next: [
                SQUARE,
                [
                    [55, 55],
                    [75, 55],
                    [75, 75]
                ]
            ],
            edit: 'move_part'
        });
        expect(get(selection)?.selection).toEqual({ level: 'part', partIndex: 1 });
    });

    it('a touch drag on another part at the part level moves that part', async () => {
        // d3-drag binds the touch listeners only on a touch device.
        Object.defineProperty(navigator, 'maxTouchPoints', { configurable: true, value: 1 });
        set('polygon-1', { level: 'part', partIndex: 0 });
        const props = createProps();
        render(PolygonEditLayer, props);
        const fill = getFills()[1];

        touch('touchstart', fill, 60, 55);
        // The selection change must not rebind the drag, which owns the touch listeners.
        await tick();
        touch('touchmove', fill, 65, 60);
        touch('touchend', fill, 65, 60);

        expect(props.save).toHaveBeenCalledWith(expect.objectContaining({ edit: 'move_part' }));
        expect(setIsMovingAnnotation).toHaveBeenLastCalledWith(false);
    });

    it('shows the new parts when the annotation prop changes', async () => {
        const { rerender } = render(PolygonEditLayer, createProps());

        await rerender({ annotation: createAnnotation([TRIANGLE]) });

        expect(getHandles()).toHaveLength(3);
        expect(getFills()).toHaveLength(1);
    });

    it('a selection past the parts after undo falls back to the annotation level and is stored', async () => {
        set('polygon-1', { level: 'part', partIndex: 1 });
        const { rerender } = render(PolygonEditLayer, createProps());
        expect(getHandles()).toHaveLength(3);

        await rerender({ annotation: createAnnotation([SQUARE]) });

        expect(getHandles()).toHaveLength(4);
        expect(get(selection)?.selection).toEqual({ level: 'annotation' });
    });

    it('unmounting during a drag sets isMovingAnnotation to false', () => {
        const { unmount } = render(PolygonEditLayer, createProps());
        mouse('mousedown', getFills()[0], 20, 20);
        expect(setIsMovingAnnotation).toHaveBeenLastCalledWith(true);

        unmount();

        expect(setIsMovingAnnotation).toHaveBeenLastCalledWith(false);
    });

    it('a drag that the unmount interrupts does not save', () => {
        const props = createProps();
        const { unmount } = render(PolygonEditLayer, props);
        mouse('mousedown', getFills()[0], 20, 20);
        mouse('mousemove', window, 30, 30);

        unmount();
        mouse('mouseup', window, 30, 30);

        expect(props.save).not.toHaveBeenCalled();
        expect(setIsMovingAnnotation).toHaveBeenLastCalledWith(false);
    });

    it('the layer ignores pointer input while isInteractive is false', () => {
        render(PolygonEditLayer, { ...createProps(), isInteractive: false });

        for (const element of [...getFills(), ...getHandles(), ...getEdges()]) {
            expect(element).toHaveAttribute('pointer-events', 'none');
        }
    });

    it('unmounting clears the part or vertex selection', () => {
        set('polygon-1', { level: 'part', partIndex: 0 });
        const { unmount } = render(PolygonEditLayer, createProps());

        unmount();

        expect(get(selection)).toBeNull();
    });

    it('a click that the unmount interrupts keeps the selection cleared', () => {
        const { unmount } = render(PolygonEditLayer, createProps());
        mouse('mousedown', getFills()[0], 20, 20);

        unmount();
        mouse('mouseup', window, 20, 20);

        expect(get(selection)).toBeNull();
    });

    it('handle radius stays 5 screen pixels', () => {
        render(PolygonEditLayer, { ...createProps(), scale: 2 });

        expect(getHandles()[0]).toHaveAttribute('r', '2.5');
    });

    it('shows the class label at the moved box when showLabel is set', async () => {
        const { container } = render(PolygonEditLayer, { ...createProps(), showLabel: true });
        const label = () => container.querySelector('[data-label="car"]');
        expect(label()).toHaveAttribute('transform', 'translate(10, 10)');

        mouse('mousedown', getFills()[0], 20, 20);
        mouse('mousemove', window, 30, 25);

        await vi.waitFor(() => expect(label()).toHaveAttribute('transform', 'translate(20, 15)'));
        mouse('mouseup', window, 30, 25);
    });
    it('dragging the split point of an edge saves one inserted vertex and selects it', async () => {
        const props = createProps();
        render(PolygonEditLayer, props);

        mouse('mousedown', getEdges()[0], 20, 12);
        mouse('mousemove', window, 20, 5);
        mouse('mouseup', window, 20, 5);

        expect(props.save).toHaveBeenCalledOnce();
        expect(props.save).toHaveBeenCalledWith({
            annotationId: 'polygon-1',
            previous: [SQUARE, TRIANGLE],
            next: [[[10, 10], [20, 5], ...SQUARE.slice(1)], TRIANGLE],
            edit: 'insert_vertex'
        });
        await vi.waitFor(() =>
            expect(get(selection)?.selection).toEqual({
                level: 'vertex',
                partIndex: 0,
                vertexIndex: 1,
                fromPart: false
            })
        );
    });

    it('shows the split point on the edge under the pointer', async () => {
        render(PolygonEditLayer, { ...createProps(), scale: 2 });
        const edge = getEdges()[0];
        expect(edge).toHaveAttribute('stroke-width', '6');

        edge.dispatchEvent(
            new MouseEvent('pointermove', { bubbles: true, clientX: 20, clientY: 13 })
        );

        const splitPoint = await screen.findByTestId('polygon-split-point');
        expect([splitPoint.getAttribute('cx'), splitPoint.getAttribute('cy')]).toEqual([
            '20',
            '10'
        ]);
        expect(splitPoint).toHaveAttribute('r', '2.5');
    });

    it('shows the edges of the selected part only', () => {
        set('polygon-1', { level: 'part', partIndex: 1 });
        render(PolygonEditLayer, createProps());

        expect(getEdges()).toHaveLength(3);
    });

    it('Delete on a selected vertex of a triangle part saves without that part', () => {
        set('polygon-1', { level: 'vertex', partIndex: 1, vertexIndex: 0, fromPart: true });
        const props = createProps();
        const { component } = render(PolygonEditLayer, props);

        expect(component.handleKeyDown(keyDown('Delete'))).toBe(true);

        expect(props.save).toHaveBeenCalledWith({
            annotationId: 'polygon-1',
            previous: [SQUARE, TRIANGLE],
            next: [SQUARE],
            edit: 'delete_vertex'
        });
        expect(get(selection)?.selection).toEqual({ level: 'annotation' });
    });

    it('Delete on a selected vertex of a larger part keeps its part selected', () => {
        set('polygon-1', { level: 'vertex', partIndex: 0, vertexIndex: 1, fromPart: false });
        const props = createProps();
        const { component } = render(PolygonEditLayer, props);

        component.handleKeyDown(keyDown('Backspace'));

        expect(props.save).toHaveBeenCalledWith(
            expect.objectContaining({
                next: [[SQUARE[0], SQUARE[2], SQUARE[3]], TRIANGLE],
                edit: 'delete_vertex'
            })
        );
        expect(get(selection)?.selection).toEqual({ level: 'part', partIndex: 0 });
    });

    it('Delete on a selected part saves without it and selects the annotation level', () => {
        set('polygon-1', { level: 'part', partIndex: 0 });
        const props = createProps();
        const { component } = render(PolygonEditLayer, props);

        component.handleKeyDown(keyDown('Delete'));

        expect(props.save).toHaveBeenCalledWith(
            expect.objectContaining({ next: [TRIANGLE], edit: 'delete_part' })
        );
        expect(get(selection)?.selection).toEqual({ level: 'annotation' });
    });

    it('a repeated Delete press does nothing', () => {
        set('polygon-1', { level: 'vertex', partIndex: 0, vertexIndex: 1, fromPart: false });
        const props = createProps();
        const { component } = render(PolygonEditLayer, props);

        expect(component.handleKeyDown(keyDown('Delete', { repeat: true }))).toBe(false);

        expect(props.save).not.toHaveBeenCalled();
        expect(deleteWithUndo).not.toHaveBeenCalled();
    });

    it('Delete at the annotation level deselects the deleted polygon', async () => {
        const { component } = render(PolygonEditLayer, createProps());

        component.handleKeyDown(keyDown('Delete'));

        await vi.waitFor(() => expect(labelContext.annotationId).toBeNull());
    });

    it('Delete on the selected last part deletes the annotation', () => {
        set('polygon-1', { level: 'vertex', partIndex: 0, vertexIndex: 2, fromPart: false });
        const props = createProps([TRIANGLE]);
        const { component } = render(PolygonEditLayer, props);

        component.handleKeyDown(keyDown('Delete'));

        expect(deleteWithUndo).toHaveBeenCalledWith(props.annotation, expect.any(Function));
        deleteWithUndo.mock.lastCall?.[1]();
        expect(props.refetch).toHaveBeenCalledOnce();
        expect(props.save).not.toHaveBeenCalled();
    });

    it('Delete at the annotation level deletes the annotation with the displayed parts', () => {
        const props = createProps();
        const { component } = render(PolygonEditLayer, props);

        expect(component.handleKeyDown(keyDown('Delete'))).toBe(true);

        expect(deleteWithUndo).toHaveBeenCalledWith(props.annotation, expect.any(Function));
        deleteWithUndo.mock.lastCall?.[1]();
        expect(props.refetch).toHaveBeenCalledOnce();
        expect(props.save).not.toHaveBeenCalled();
    });

    it('other keys are not used', () => {
        const { component } = render(PolygonEditLayer, createProps());

        expect(component.handleKeyDown(keyDown('a'))).toBe(false);
    });
});
