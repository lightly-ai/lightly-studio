import type { PolygonPoint } from '#lib/utils/index.ts';

// d3-drag reads `event.view`, which jsdom does not fill in for dispatched events.
const dispatchMouse = (type: string, target: EventTarget, [clientX, clientY]: PolygonPoint) => {
    const event = new MouseEvent(type, { bubbles: true, button: 0, clientX, clientY });
    Object.defineProperty(event, 'view', { value: window });
    target.dispatchEvent(event);
};

/** Clicks the point on the drawer's rect. jsdom puts the rect at 0, 0 with scale 1. */
export const clickPolygonPoint = (rect: Element, point: PolygonPoint) => {
    dispatchMouse('mousedown', rect, point);
    dispatchMouse('mouseup', window, point);
};

/** Clicks each vertex, then clicks the first vertex again to close the polygon. */
export const drawPolygon = (rect: Element, vertices: PolygonPoint[]) => {
    [...vertices, vertices[0]].forEach((point) => clickPolygonPoint(rect, point));
};
