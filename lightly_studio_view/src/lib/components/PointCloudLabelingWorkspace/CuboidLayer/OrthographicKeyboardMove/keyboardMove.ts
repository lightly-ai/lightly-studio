import { Quaternion, Vector3, type Camera, type Object3D } from 'three';

const STEP_METERS = 0.1;
/** Screen direction (right, up) of each arrow key. */
const SCREEN_DIRECTIONS: Partial<Record<string, readonly [number, number]>> = {
    ArrowUp: [0, 1],
    ArrowDown: [0, -1],
    ArrowLeft: [-1, 0],
    ArrowRight: [1, 0]
};

type MoveKeyEvent = Pick<KeyboardEvent, 'key' | 'ctrlKey' | 'shiftKey' | 'altKey' | 'metaKey'>;

export function isArrowKey(key: string): boolean {
    return SCREEN_DIRECTIONS[key] !== undefined;
}

// Outside macOS, Meta is the Windows or Super key, which the system uses for its own shortcuts.
function isMacPlatform(): boolean {
    return typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.userAgent);
}

/** Whether `key` is the modifier of the shortcut: Ctrl, or Cmd on macOS. */
export function isMoveModifierKey(key: string): boolean {
    return key === 'Control' || (key === 'Meta' && isMacPlatform());
}

/**
 * Returns the world offset of one Ctrl+Arrow press, or Cmd+Arrow on macOS, in the screen plane
 * of `camera`, or null for another key. macOS uses Ctrl+Arrow to switch desktops.
 */
export function getKeyboardMoveOffset(event: MoveKeyEvent, camera: Camera): Vector3 | null {
    const direction = SCREEN_DIRECTIONS[event.key];
    const isCmdModifier = event.metaKey && isMacPlatform();
    const hasMoveModifier = event.ctrlKey || isCmdModifier;
    const hasOtherModifier = event.shiftKey || event.altKey || (event.metaKey && !isCmdModifier);
    if (!direction || !hasMoveModifier || hasOtherModifier) return null;
    return new Vector3(direction[0], direction[1], 0)
        .applyQuaternion(camera.getWorldQuaternion(new Quaternion()))
        .multiplyScalar(STEP_METERS);
}

/** Moves `object` by an offset in world space. */
export function moveObjectInWorld(object: Object3D, offset: Vector3): void {
    const parentInverse =
        object.parent?.getWorldQuaternion(new Quaternion()).invert() ?? new Quaternion();
    object.position.add(offset.clone().applyQuaternion(parentInverse));
}
