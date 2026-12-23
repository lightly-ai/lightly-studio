import { useParentObject3D, useThrelte } from '@threlte/core';
import { onMount } from 'svelte';
import { isOverlayTarget, isTextInputTarget } from '#lib/utils/index.ts';
import { captureTransformSnapshot } from '../cuboidTransform';
import type { useOrthographicDrag } from '../useOrthographicDrag.svelte';
import {
    getKeyboardMoveOffset,
    isArrowKey,
    isMoveModifierKey,
    moveObjectInWorld
} from './keyboardMove';

/** Controls that use the arrow keys themselves. */
const ARROW_KEY_CONTROLS = 'select, [role="slider"]';

function isKeyboardControlTarget(target: EventTarget | null): boolean {
    const isArrowKeyControl =
        target instanceof HTMLElement && target.closest(ARROW_KEY_CONTROLS) !== null;
    return isTextInputTarget(target) || isArrowKeyControl || isOverlayTarget(target);
}

type DragParams = Parameters<typeof useOrthographicDrag>[0];
interface Params extends Pick<
    DragParams,
    'onTransformEnd' | 'onTransformPreview' | 'onInteractionStart'
> {
    /** Whether this viewport receives the keyboard shortcuts. */
    isActive: () => boolean;
    /** Whether a pointer drag moves the object. The drag owns the move until it ends. */
    isPointerDragging: () => boolean;
}

interface KeyboardMove {
    /** Commits a pending keyboard move, so that another interaction can start. */
    commit: () => void;
}

/**
 * Moves the parent object in the screen plane with Ctrl+Arrow, or Cmd+Arrow on macOS. A held
 * key previews each step and commits once when the key or the modifier is released.
 */
export function useKeyboardMove(params: Params): KeyboardMove {
    const { camera, invalidate } = useThrelte();
    const parent = useParentObject3D();
    let snapshot: ReturnType<typeof captureTransformSnapshot> | null = null;

    function onKeyDown(event: KeyboardEvent): void {
        const object = parent.current;
        const canMove = params.isActive() && !params.isPointerDragging();
        if (!object || !canMove || isKeyboardControlTarget(event.target)) return;
        const offset = getKeyboardMoveOffset(event, camera.current);
        if (!offset) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        if (!snapshot) {
            snapshot = captureTransformSnapshot(object);
            params.onInteractionStart?.();
        }
        moveObjectInWorld(object, offset);
        params.onTransformPreview?.(object);
        invalidate();
    }

    // While Cmd is held, macOS sends no keyup for the arrow, so the Cmd release commits.
    function onKeyUp(event: KeyboardEvent): void {
        if (isArrowKey(event.key) || isMoveModifierKey(event.key)) commit();
    }

    function commit(): void {
        const object = parent.current;
        if (!snapshot || !object) return;
        params.onTransformEnd?.(object, snapshot);
        snapshot = null;
    }

    onMount(() => {
        window.addEventListener('keydown', onKeyDown, true);
        window.addEventListener('keyup', onKeyUp, true);
        window.addEventListener('blur', commit);
        return () => {
            window.removeEventListener('keydown', onKeyDown, true);
            window.removeEventListener('keyup', onKeyUp, true);
            window.removeEventListener('blur', commit);
            commit();
        };
    });

    return { commit };
}
