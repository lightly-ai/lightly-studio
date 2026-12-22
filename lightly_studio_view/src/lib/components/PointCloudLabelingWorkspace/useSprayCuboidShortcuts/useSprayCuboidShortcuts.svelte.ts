import { isOverlayTarget, isTextInputTarget } from '#lib/utils/index.ts';
import type { SprayCuboid } from '#lib/components/PointCloudLabelingWorkspace/SprayCuboid/index.ts';

const ERASE_KEY = 'r';
const CONFIRM_KEYS = new Set(['Enter', 'Escape']);
const BRUSH_STEP_BY_KEY: Record<string, 1 | -1> = { z: -1, x: 1 };
const ACTIVATION_TARGET =
    'button, a, select, summary, [role="button"], [role="combobox"], [role="menuitem"], [role="option"], [role="tab"]';
const LISTENER_OPTIONS = { capture: true } as const;

interface Params {
    getIsActive: () => boolean;
    spray: SprayCuboid;
}

/**
 * Handles the spray keys while the spray tool is active: Enter saves, Escape clears, Z and X
 * change the brush size, and a held R removes points.
 */
export function useSprayCuboidShortcuts({ getIsActive, spray }: Params): void {
    function getKeyDownAction(event: KeyboardEvent): (() => void) | undefined {
        if (isEraseKey(event)) return () => spray.setErasing(true);
        if (event.key === 'Escape') return spray.clear;
        if (event.key === 'Enter' && !event.repeat) return saveSpray;
        const brushStep = BRUSH_STEP_BY_KEY[event.key.toLowerCase()];
        if (brushStep) return () => spray.stepBrushRadius(brushStep);
        return undefined;
    }

    function saveSpray(): void {
        // The cuboid creation shows its own error message.
        spray.save().catch(() => undefined);
    }

    function onKeyDown(event: KeyboardEvent): void {
        if (!getIsActive() || !isSprayKeyEvent(event)) return;
        const action = getKeyDownAction(event);
        if (!action) return;
        event.preventDefault();
        // R and the brush-size keys must not also reach the header. Menus still need Enter and Escape.
        if (isEraseKey(event) || event.key.toLowerCase() in BRUSH_STEP_BY_KEY) {
            event.stopPropagation();
        }
        action();
    }

    function onKeyUp(event: KeyboardEvent): void {
        if (!getIsActive() || !isEraseKey(event)) return;
        // A release always ends erasing, so a modifier or a focused input cannot leave it on.
        spray.setErasing(false);
        if (!isSprayKeyEvent(event)) return;
        event.preventDefault();
        event.stopPropagation();
    }

    function onBlur(): void {
        // The key up of a held R does not come when the window loses focus.
        spray.setErasing(false);
    }

    $effect(() => {
        // The capture phase runs before the header shortcuts, so a spray key never fires both actions.
        window.addEventListener('keydown', onKeyDown, LISTENER_OPTIONS);
        window.addEventListener('keyup', onKeyUp, LISTENER_OPTIONS);
        window.addEventListener('blur', onBlur);
        return () => {
            window.removeEventListener('keydown', onKeyDown, LISTENER_OPTIONS);
            window.removeEventListener('keyup', onKeyUp, LISTENER_OPTIONS);
            window.removeEventListener('blur', onBlur);
        };
    });
}

function isEraseKey(event: KeyboardEvent): boolean {
    // Shift and Caps Lock give an uppercase R.
    return event.key.toLowerCase() === ERASE_KEY;
}

function isSprayKeyEvent(event: KeyboardEvent): boolean {
    if (event.ctrlKey || event.metaKey || event.altKey) return false;
    if (isTextInputTarget(event.target) || isBlockedOverlay(event.target)) return false;
    // Enter and Escape activate the focused control. The spray actions stay on the workspace.
    if (CONFIRM_KEYS.has(event.key) && isActivationTarget(event.target)) return false;
    return true;
}

function isBlockedOverlay(target: EventTarget | null): boolean {
    if (isOverlayTarget(target)) return true;
    return target instanceof Element && target.closest('[role="alertdialog"]') !== null;
}

function isActivationTarget(target: EventTarget | null): boolean {
    return target instanceof Element && target.closest(ACTIVATION_TARGET) !== null;
}
