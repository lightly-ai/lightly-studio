import { afterEach, describe, expect, it, vi } from 'vitest';
import { Object3D, OrthographicCamera, Vector3 } from 'three';
import { getKeyboardMoveOffset, isMoveModifierKey, moveObjectInWorld } from './keyboardMove';

const ctrl = { ctrlKey: true, shiftKey: false, altKey: false, metaKey: false };

function createSideCamera() {
    // Looks along -X with Z up: screen right is +Y.
    const camera = new OrthographicCamera();
    camera.up.set(0, 0, 1);
    camera.position.set(10, 0, 0);
    camera.lookAt(0, 0, 0);
    camera.updateMatrixWorld();
    return camera;
}

describe('getKeyboardMoveOffset', () => {
    it.each([
        ['ArrowRight', [0, 0.1, 0]],
        ['ArrowLeft', [0, -0.1, 0]],
        ['ArrowUp', [0, 0, 0.1]],
        ['ArrowDown', [0, 0, -0.1]]
    ] as const)('moves %s along the screen axis of the camera', (key, expected) => {
        const offset = getKeyboardMoveOffset({ ...ctrl, key }, createSideCamera());
        expect(offset?.toArray()).toEqual(expected.map((value) => expect.closeTo(value)));
    });

    describe('Cmd', () => {
        afterEach(() => vi.restoreAllMocks());
        const cmd = { ...ctrl, ctrlKey: false, metaKey: true, key: 'ArrowUp' };

        it('replaces Ctrl on macOS', () => {
            vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Macintosh');
            expect(getKeyboardMoveOffset(cmd, createSideCamera())?.z).toBeCloseTo(0.1);
            expect(isMoveModifierKey('Meta')).toBe(true);
        });

        it('is the Windows key elsewhere, which does not move the cuboid', () => {
            vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Windows NT 10.0');
            expect(getKeyboardMoveOffset(cmd, createSideCamera())).toBeNull();
            expect(getKeyboardMoveOffset({ ...cmd, ctrlKey: true }, createSideCamera())).toBeNull();
            expect(isMoveModifierKey('Meta')).toBe(false);
        });
    });

    it.each([
        { ...ctrl, ctrlKey: false, key: 'ArrowUp' },
        { ...ctrl, shiftKey: true, key: 'ArrowUp' },
        { ...ctrl, altKey: true, key: 'ArrowUp' },
        { ...ctrl, key: 'a' }
    ])('ignores keys other than Ctrl+Arrow or Cmd+Arrow: %o', (event) => {
        expect(getKeyboardMoveOffset(event, createSideCamera())).toBeNull();
    });
});

describe('moveObjectInWorld', () => {
    it('converts the world offset into the parent space', () => {
        const parent = new Object3D();
        parent.quaternion.setFromAxisAngle(new Vector3(0, 0, 1), Math.PI / 2);
        const object = new Object3D();
        parent.add(object);
        parent.updateMatrixWorld();
        moveObjectInWorld(object, new Vector3(1, 0, 0));
        parent.updateMatrixWorld();
        expect(object.getWorldPosition(new Vector3()).toArray()).toEqual([
            expect.closeTo(1),
            expect.closeTo(0),
            expect.closeTo(0)
        ]);
    });
});
