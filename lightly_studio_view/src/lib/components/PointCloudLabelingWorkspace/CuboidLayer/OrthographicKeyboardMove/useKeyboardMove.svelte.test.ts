import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Object3D, OrthographicCamera } from 'three';
import { render } from '@testing-library/svelte';
import KeyboardMoveHarness from './KeyboardMoveHarness.svelte';

const mocks = vi.hoisted(() => ({
    useThrelte: vi.fn(),
    useParentObject3D: vi.fn()
}));
vi.mock('@threlte/core', () => ({
    useThrelte: mocks.useThrelte,
    useParentObject3D: mocks.useParentObject3D
}));

let object: Object3D;
let unmount: () => void = () => {};
const callbacks = {
    onTransformEnd: vi.fn(),
    onTransformPreview: vi.fn(),
    onInteractionStart: vi.fn()
};

beforeEach(() => {
    vi.clearAllMocks();
    object = new Object3D();
    // A top view: screen right is +X and screen up is +Y.
    const camera = new OrthographicCamera();
    camera.position.set(0, 0, 10);
    camera.lookAt(0, 0, 0);
    camera.updateMatrixWorld();
    mocks.useThrelte.mockReturnValue({ camera: { current: camera }, invalidate: vi.fn() });
    mocks.useParentObject3D.mockReturnValue({ current: object });
});
afterEach(() => unmount());

function setup(isActive = true) {
    unmount = render(KeyboardMoveHarness, {
        props: { ...callbacks, isActive: () => isActive }
    }).unmount;
}

function press(
    type: 'keydown' | 'keyup',
    key: string,
    modifiers: KeyboardEventInit = { ctrlKey: true }
) {
    const event = new KeyboardEvent(type, { key, ...modifiers, cancelable: true });
    window.dispatchEvent(event);
    return event;
}

describe('keyboard move', () => {
    it('previews each step of a held key and commits once on release', () => {
        setup();
        const first = press('keydown', 'ArrowRight');
        press('keydown', 'ArrowRight');
        expect(first.defaultPrevented).toBe(true);
        expect(object.position.x).toBeCloseTo(0.2);
        expect(callbacks.onInteractionStart).toHaveBeenCalledOnce();
        expect(callbacks.onTransformPreview).toHaveBeenCalledTimes(2);
        expect(callbacks.onTransformEnd).not.toHaveBeenCalled();

        press('keyup', 'ArrowRight');
        expect(callbacks.onTransformEnd).toHaveBeenCalledOnce();
        expect(callbacks.onTransformEnd.mock.calls[0][1].position.x).toBe(0);
    });

    it('commits when Ctrl is released before the arrow', () => {
        setup();
        press('keydown', 'ArrowUp');
        press('keyup', 'Control', {});
        expect(object.position.y).toBeCloseTo(0.1);
        expect(callbacks.onTransformEnd).toHaveBeenCalledOnce();
    });

    it('moves with Cmd and commits when Cmd is released', () => {
        setup();
        press('keydown', 'ArrowUp', { metaKey: true });
        expect(object.position.y).toBeCloseTo(0.1);
        press('keyup', 'Meta', {});
        expect(callbacks.onTransformEnd).toHaveBeenCalledOnce();
    });

    it('leaves the arrow keys to a focused slider', () => {
        setup();
        const slider = document.createElement('div');
        slider.setAttribute('role', 'slider');
        document.body.append(slider);
        const event = new KeyboardEvent('keydown', {
            key: 'ArrowUp',
            ctrlKey: true,
            cancelable: true,
            bubbles: true
        });
        slider.dispatchEvent(event);
        slider.remove();
        expect(event.defaultPrevented).toBe(false);
        expect(object.position.y).toBe(0);
    });

    it('ignores the shortcut in an inactive viewport', () => {
        setup(false);
        const event = press('keydown', 'ArrowUp');
        expect(event.defaultPrevented).toBe(false);
        expect(object.position.y).toBe(0);
        expect(callbacks.onInteractionStart).not.toHaveBeenCalled();
    });
});
