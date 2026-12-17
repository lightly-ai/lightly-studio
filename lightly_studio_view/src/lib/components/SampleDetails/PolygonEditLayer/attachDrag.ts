import type { DragBehavior } from 'd3-drag';
import { select } from 'd3-selection';

/** A Svelte attachment that binds the drag behavior to the element. */
export const attachDrag =
    <HandleElement extends SVGElement>(behavior: DragBehavior<HandleElement, unknown, unknown>) =>
    (element: HandleElement) => {
        const handle = select(element);
        handle.call(behavior);
        return () => {
            handle.on('.drag', null);
        };
    };
