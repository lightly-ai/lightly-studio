import type { ScreenPoint } from '#lib/components/PointCloudLabelingWorkspace/CuboidDraft/index.ts';

let lastClientPointer: ScreenPoint | null = null;

// The cursor mounts when the spray tool starts. The pointer may already be over the viewport,
// and the browser does not report that position until the next move. The capture phase runs before
// the canvas handlers that stop propagation while a cuboid is dragged.
if (typeof window !== 'undefined') {
    window.addEventListener(
        'pointermove',
        (event: PointerEvent) => {
            lastClientPointer = { x: event.clientX, y: event.clientY };
        },
        { capture: true }
    );
}

/** Last pointer position in client pixels, or null before the pointer has moved. */
export function getLastClientPointer(): ScreenPoint | null {
    return lastClientPointer;
}
