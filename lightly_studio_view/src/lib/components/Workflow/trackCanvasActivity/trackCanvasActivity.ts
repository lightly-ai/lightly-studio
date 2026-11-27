import type { ActionReturn } from 'svelte/action';

const POINTER_EVENTS = ['pointermove', 'pointerdown', 'wheel'] as const;

/**
 * Reports the user's work on the annotation canvas: mouse moves, clicks and wheel turns on it,
 * and key presses while the mouse is over it or the key goes to an element inside it.
 * Nothing is reported for activity elsewhere on the page.
 */
export function trackCanvasActivity(
    canvas: HTMLElement,
    onActivity: () => void
): ActionReturn<() => void> {
    let hovering = false;
    const enter = () => (hovering = true);
    const leave = () => (hovering = false);
    const onKey = (event: KeyboardEvent) => {
        if (hovering || (event.target instanceof Node && canvas.contains(event.target))) {
            onActivity();
        }
    };
    canvas.addEventListener('pointerenter', enter);
    canvas.addEventListener('pointerleave', leave);
    for (const type of POINTER_EVENTS) {
        canvas.addEventListener(type, onActivity, { passive: true });
    }
    window.addEventListener('keydown', onKey);
    return {
        destroy() {
            canvas.removeEventListener('pointerenter', enter);
            canvas.removeEventListener('pointerleave', leave);
            for (const type of POINTER_EVENTS) {
                canvas.removeEventListener(type, onActivity);
            }
            window.removeEventListener('keydown', onKey);
        }
    };
}
