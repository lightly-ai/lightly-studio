import { afterEach, describe, expect, it, vi } from 'vitest';
import { trackCanvasActivity } from './trackCanvasActivity';

/** Mounts a canvas and an element beside it, with activity tracked on the canvas. */
const setup = () => {
    const canvas = document.createElement('div');
    const outside = document.createElement('button');
    document.body.append(canvas, outside);
    const onActivity = vi.fn();
    const { destroy } = trackCanvasActivity(canvas, onActivity);
    return { canvas, outside, onActivity, destroy };
};

// jsdom has no PointerEvent; listeners only see the event type.
const pointer = (type: string, bubbles = true) => new MouseEvent(type, { bubbles });
const key = () => new KeyboardEvent('keydown', { key: 'b', bubbles: true });

describe('trackCanvasActivity', () => {
    afterEach(() => {
        document.body.innerHTML = '';
    });

    it('counts mouse moves, clicks and wheel turns on the canvas', () => {
        const { canvas, onActivity } = setup();

        canvas.dispatchEvent(pointer('pointermove'));
        canvas.dispatchEvent(pointer('pointerdown'));
        canvas.dispatchEvent(new WheelEvent('wheel', { bubbles: true }));

        expect(onActivity).toHaveBeenCalledTimes(3);
    });

    it('ignores the mouse and keyboard outside the canvas', () => {
        const { outside, onActivity } = setup();

        outside.dispatchEvent(pointer('pointermove'));
        outside.dispatchEvent(pointer('pointerdown'));
        outside.dispatchEvent(key());

        expect(onActivity).not.toHaveBeenCalled();
    });

    it('counts key presses only while the mouse is over the canvas', () => {
        const { canvas, onActivity } = setup();

        canvas.dispatchEvent(pointer('pointerenter', false));
        document.body.dispatchEvent(key());
        canvas.dispatchEvent(pointer('pointerleave', false));
        document.body.dispatchEvent(key());

        expect(onActivity).toHaveBeenCalledTimes(1);
    });

    it('counts key presses inside the canvas', () => {
        const { canvas, onActivity } = setup();
        const input = document.createElement('input');
        canvas.append(input);

        input.dispatchEvent(key());

        expect(onActivity).toHaveBeenCalledTimes(1);
    });

    it('stops counting once detached', () => {
        const { canvas, onActivity, destroy } = setup();
        canvas.dispatchEvent(pointer('pointerenter', false));

        destroy?.();
        canvas.dispatchEvent(pointer('pointermove'));
        document.body.dispatchEvent(key());

        expect(onActivity).not.toHaveBeenCalled();
    });
});
