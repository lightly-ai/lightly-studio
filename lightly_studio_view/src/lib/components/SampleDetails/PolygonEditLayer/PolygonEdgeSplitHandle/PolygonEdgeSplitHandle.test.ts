import { render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import type { PolygonParts } from '#lib/utils/index.ts';
import PolygonEdgeSplitHandle from './PolygonEdgeSplitHandle.svelte';

const SQUARE: PolygonParts[number] = [
    [10, 10],
    [30, 10],
    [30, 30],
    [10, 30]
];

const createProps = (edgeStartIndex: number) => ({
    start: SQUARE[edgeStartIndex],
    end: SQUARE[(edgeStartIndex + 1) % SQUARE.length],
    partIndex: 0,
    edgeStartIndex,
    scale: 1,
    colorStroke: 'rgb(1, 2, 3)',
    isInteractive: true,
    dragCallbacks: {
        getParts: () => [SQUARE],
        bounds: { width: 100, height: 100 },
        onStart: vi.fn(),
        onPreview: vi.fn(),
        onCommit: vi.fn(),
        onEnd: vi.fn()
    },
    onInsertVertex: vi.fn()
});

// d3-drag reads `event.view`, which jsdom does not fill in for dispatched events.
const mouse = (type: string, target: EventTarget, clientX: number, clientY: number) => {
    const event = new MouseEvent(type, { bubbles: true, button: 0, clientX, clientY });
    Object.defineProperty(event, 'view', { value: window });
    target.dispatchEvent(event);
};

const getEdge = () => screen.getByTestId('polygon-edge-split-target');

describe('PolygonEdgeSplitHandle', () => {
    it('a drag on the closing edge appends the vertex and selects it', () => {
        const props = createProps(3);
        render(PolygonEdgeSplitHandle, props);

        mouse('mousedown', getEdge(), 9, 20);
        mouse('mousemove', window, 5, 20);
        mouse('mouseup', window, 5, 20);

        expect(props.dragCallbacks.onCommit).toHaveBeenCalledWith(
            [SQUARE],
            [[...SQUARE, [5, 20]]],
            'insert_vertex'
        );
        expect(props.onInsertVertex).toHaveBeenCalledWith(0, 4);
    });

    it('shows the split point on the edge under the pointer', async () => {
        render(PolygonEdgeSplitHandle, { ...createProps(0), scale: 2 });
        expect(getEdge()).toHaveAttribute('stroke-width', '6');

        getEdge().dispatchEvent(
            new MouseEvent('pointermove', { bubbles: true, clientX: 20, clientY: 13 })
        );

        const splitPoint = await screen.findByTestId('polygon-split-point');
        expect([splitPoint.getAttribute('cx'), splitPoint.getAttribute('cy')]).toEqual([
            '20',
            '10'
        ]);
        expect(splitPoint).toHaveAttribute('r', '2.5');
    });
});
