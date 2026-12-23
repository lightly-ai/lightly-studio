import type { DragBehavior } from 'd3-drag';
import { describe, expect, it, vi } from 'vitest';
import type { PolygonParts } from '#lib/utils/index.ts';
import { createFillDrag, createSplitDrag, createVertexDrag } from './createPolygonEditDrags';

const BOUNDS = { width: 100, height: 100 };
const START_PARTS: PolygonParts = [
    [
        [10, 10],
        [30, 10],
        [30, 30]
    ]
];

const createCallbacks = (getParts: () => PolygonParts = () => START_PARTS) => ({
    getParts,
    bounds: BOUNDS,
    onStart: vi.fn(),
    onPreview: vi.fn(),
    onCommit: vi.fn(),
    onEnd: vi.fn()
});

type Listener = (event: unknown) => void;

// Calls the registered listeners directly, as d3 would with a real pointer.
const fire = <HandleElement extends SVGElement>(
    behavior: DragBehavior<HandleElement, unknown, unknown>,
    type: string,
    x: number,
    y: number
) =>
    (behavior.on(type) as Listener)({
        x,
        y,
        subject: { x: 10, y: 10 },
        identifier: 'mouse',
        // The tests use a zoom of 1: screen pixels equal image pixels.
        sourceEvent: { clientX: x, clientY: y }
    });

// d3 sends a touch event, which lists the changed touches instead of a client position.
const fireTouch = <HandleElement extends SVGElement>(
    behavior: DragBehavior<HandleElement, unknown, unknown>,
    type: string,
    identifier: number,
    x: number,
    y: number
) =>
    (behavior.on(type) as Listener)({
        x,
        y,
        subject: { x: 10, y: 10 },
        identifier,
        sourceEvent: { changedTouches: [{ identifier, clientX: x, clientY: y }] }
    });

const runDrag = <HandleElement extends SVGElement>(
    behavior: DragBehavior<HandleElement, unknown, unknown>,
    positions: Array<[number, number]>
) => {
    fire(behavior, 'start', 10, 10);
    for (const [x, y] of positions) fire(behavior, 'drag', x, y);
    const [lastX, lastY] = positions.at(-1) ?? [10, 10];
    fire(behavior, 'end', lastX, lastY);
};

describe('createPolygonEditDrags', () => {
    it('vertex drag clamps the vertex to the image and commits move_vertex', () => {
        const callbacks = createCallbacks();

        runDrag(createVertexDrag(callbacks, 0, 1), [[150, -5]]);

        const expected = [
            [
                [10, 10],
                [100, 0],
                [30, 30]
            ]
        ];
        expect(callbacks.onStart).toHaveBeenCalledOnce();
        expect(callbacks.onPreview).toHaveBeenCalledWith(expected);
        expect(callbacks.onCommit).toHaveBeenCalledWith(START_PARTS, expected, 'move_vertex');
    });

    it('vertex drag moves a vertex grabbed off its centre by the drag offset', () => {
        const callbacks = createCallbacks();

        runDrag(createVertexDrag(callbacks, 0, 1), [[15, 12]]);

        expect(callbacks.onCommit).toHaveBeenCalledWith(
            START_PARTS,
            [
                [
                    [10, 10],
                    [35, 12],
                    [30, 30]
                ]
            ],
            'move_vertex'
        );
    });

    it('split drag inserts one vertex and commits insert_vertex', () => {
        const callbacks = createCallbacks();

        runDrag(createSplitDrag(callbacks, 0, 0), [
            [20, 5],
            [22, 6]
        ]);

        const expected = [
            [
                [10, 10],
                [22, 6],
                [30, 10],
                [30, 30]
            ]
        ];
        expect(callbacks.onCommit).toHaveBeenCalledOnce();
        expect(callbacks.onCommit).toHaveBeenCalledWith(START_PARTS, expected, 'insert_vertex');
    });

    it('split click inserts the vertex on the edge under the pointer and commits insert_vertex', () => {
        const callbacks = createCallbacks();
        const behavior = createSplitDrag(callbacks, 0, 0);

        fire(behavior, 'start', 20, 13);
        fire(behavior, 'end', 20, 13);

        const expected = [
            [
                [10, 10],
                [20, 10],
                [30, 10],
                [30, 30]
            ]
        ];
        expect(callbacks.onCommit).toHaveBeenCalledOnce();
        expect(callbacks.onCommit).toHaveBeenCalledWith(START_PARTS, expected, 'insert_vertex');
        expect(callbacks.onEnd).toHaveBeenCalledOnce();
    });

    it('fill drag without movement calls onClick and commits nothing', () => {
        const onClick = vi.fn();
        const callbacks = { ...createCallbacks(), onClick };

        runDrag(createFillDrag(callbacks, 0), []);

        expect(onClick).toHaveBeenCalledOnce();
        expect(callbacks.onCommit).not.toHaveBeenCalled();
        expect(callbacks.onEnd).toHaveBeenCalledOnce();
    });

    it('fill drag that stays within the click distance calls onClick and commits nothing', () => {
        const onClick = vi.fn();
        const callbacks = { ...createCallbacks(), onClick };

        runDrag(createFillDrag(callbacks, 0), [[11, 12]]);

        expect(onClick).toHaveBeenCalledOnce();
        expect(callbacks.onPreview).not.toHaveBeenCalled();
        expect(callbacks.onCommit).not.toHaveBeenCalled();
    });

    it('touch fill drag that stays within the click distance calls onClick', () => {
        const onClick = vi.fn();
        const callbacks = { ...createCallbacks(), onClick };
        const behavior = createFillDrag(callbacks, 0);

        fireTouch(behavior, 'start', 1, 10, 10);
        fireTouch(behavior, 'drag', 1, 11, 11);
        fireTouch(behavior, 'end', 1, 11, 11);

        expect(onClick).toHaveBeenCalledOnce();
        expect(callbacks.onCommit).not.toHaveBeenCalled();
    });

    it('fill drag that leaves the click distance and comes back calls neither onClick nor onCommit', () => {
        const onClick = vi.fn();
        const callbacks = { ...createCallbacks(), onClick };

        runDrag(createFillDrag(callbacks, 0), [
            [20, 10],
            [10, 10]
        ]);

        expect(onClick).not.toHaveBeenCalled();
        expect(callbacks.onCommit).not.toHaveBeenCalled();
        expect(callbacks.onEnd).toHaveBeenCalledOnce();
    });

    it('a second touch during a drag is ignored', () => {
        const callbacks = createCallbacks();
        const behavior = createVertexDrag(callbacks, 0, 0);

        fireTouch(behavior, 'start', 1, 10, 10);
        fireTouch(behavior, 'start', 2, 50, 50);
        fireTouch(behavior, 'drag', 2, 60, 60);
        fireTouch(behavior, 'end', 2, 60, 60);
        fireTouch(behavior, 'drag', 1, 20, 20);
        fireTouch(behavior, 'end', 1, 20, 20);

        expect(callbacks.onStart).toHaveBeenCalledOnce();
        expect(callbacks.onEnd).toHaveBeenCalledOnce();
        expect(callbacks.onCommit).toHaveBeenCalledOnce();
        expect(callbacks.onCommit.mock.calls[0][1][0][0]).toEqual([20, 20]);
    });

    it('fill drag keeps moving after it leaves the click distance', () => {
        const callbacks = { ...createCallbacks(), onClick: vi.fn() };

        runDrag(createFillDrag(callbacks, 0), [
            [20, 10],
            [11, 10]
        ]);

        expect(callbacks.onCommit).toHaveBeenCalledWith(
            START_PARTS,
            [
                [
                    [11, 10],
                    [31, 10],
                    [31, 30]
                ]
            ],
            'move_part'
        );
    });

    it('vertex drag moves the vertex by less than the click distance', () => {
        const callbacks = createCallbacks();

        runDrag(createVertexDrag(callbacks, 0, 0), [[11, 10]]);

        expect(callbacks.onCommit).toHaveBeenCalledWith(
            START_PARTS,
            [
                [
                    [11, 10],
                    [30, 10],
                    [30, 30]
                ]
            ],
            'move_vertex'
        );
    });

    it('fill drag of the annotation moves all parts and commits move_polygon', () => {
        const onClick = vi.fn();
        const callbacks = { ...createCallbacks(), onClick };

        runDrag(createFillDrag(callbacks, null), [[15, 20]]);

        const expected = [
            [
                [15, 20],
                [35, 20],
                [35, 40]
            ]
        ];
        expect(callbacks.onCommit).toHaveBeenCalledWith(START_PARTS, expected, 'move_polygon');
        expect(onClick).not.toHaveBeenCalled();
    });

    it('fill drag of one part commits move_part', () => {
        const callbacks = { ...createCallbacks(), onClick: vi.fn() };

        runDrag(createFillDrag(callbacks, 0), [[15, 20]]);

        expect(callbacks.onCommit).toHaveBeenCalledWith(
            START_PARTS,
            expect.anything(),
            'move_part'
        );
    });

    it('a drag commits the parts from its start as previous', () => {
        let current = START_PARTS;
        const callbacks = createCallbacks(() => current);
        callbacks.onPreview.mockImplementation((parts: PolygonParts) => (current = parts));

        runDrag(createVertexDrag(callbacks, 0, 0), [
            [20, 20],
            [25, 25]
        ]);

        const [previous, next] = callbacks.onCommit.mock.calls[0];
        expect(previous).toBe(START_PARTS);
        expect(next[0][0]).toEqual([25, 25]);
    });

    it('onEnd runs after onCommit', () => {
        const callbacks = createCallbacks();

        runDrag(createVertexDrag(callbacks, 0, 0), [[20, 20]]);

        expect(callbacks.onCommit.mock.invocationCallOrder[0]).toBeLessThan(
            callbacks.onEnd.mock.invocationCallOrder[0]
        );
    });

    it('onEnd runs when onCommit throws', () => {
        const callbacks = createCallbacks();
        callbacks.onCommit.mockImplementation(() => {
            throw new Error('commit failed');
        });

        expect(() => runDrag(createVertexDrag(callbacks, 0, 0), [[20, 20]])).toThrow(
            'commit failed'
        );
        expect(callbacks.onEnd).toHaveBeenCalledOnce();
    });

    it('a vertex drag that ends where it began commits nothing', () => {
        const callbacks = createCallbacks();

        runDrag(createVertexDrag(callbacks, 0, 0), [[10, 10]]);

        expect(callbacks.onCommit).not.toHaveBeenCalled();
        expect(callbacks.onEnd).toHaveBeenCalledOnce();
    });
});
