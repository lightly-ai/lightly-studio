import { isOverlayTarget, isTextInputTarget } from '$lib/utils';
import type { SprayCuboid } from '../SprayCuboid';

const ERASE_KEY = 'e';
const CONFIRM_KEYS = new Set(['Enter', 'Escape']);
const BRUSH_STEP_BY_KEY: Record<string, 1 | -1> = { '-': -1, '=': 1 };
const ACTIVATION_TARGET =
    'button, a, select, summary, [role="button"], [role="combobox"], [role="menuitem"], [role="option"], [role="tab"]';
const LISTENER_OPTIONS = { capture: true } as const;

interface Params {
    getIsActive: () => boolean;
    spray: SprayCuboid;
}

/**
 * Handles the spray keys while the spray tool is active: Enter saves, Escape clears, `-` and `=`
 * change the brush size, and a held E removes points.
 */
export function useSprayCuboidShortcuts({ getIsActive, spray }: Params): void {
    function getKeyDownAction(event: KeyboardEvent): (() => void) | undefined {
        if (isEraseKey(event)) return () => spray.setErasing(true);
        if (event.key === 'Escape') return spray.clear;
        if (event.key === 'Enter' && !event.repeat) return saveSpray;
        const brushStep = BRUSH_STEP_BY_KEY[event.key];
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
        // E and the brush-size keys are shared with the header. Menus still need Enter and Escape.
        if (isEraseKey(event) || event.key in BRUSH_STEP_BY_KEY) event.stopPropagation();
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
        // The key up of a held E does not come when the window loses focus.
        spray.setErasing(false);
    }

    $effect(() => {
        // The capture phase runs before the edit mode shortcut of the header, which also uses E.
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
    // Shift and Caps Lock give an uppercase E.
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
