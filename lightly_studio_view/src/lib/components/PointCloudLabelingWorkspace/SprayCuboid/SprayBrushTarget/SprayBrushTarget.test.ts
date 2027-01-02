import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/svelte';
import { OrthographicCamera, PerspectiveCamera } from 'three';
import type { PointBatch } from '#lib/components/PointCloudViewer/index.ts';
import SprayBrushTarget from './SprayBrushTarget.svelte';
import { createSpraySelection } from '../spraySelection.svelte';
import type { SprayCuboid } from '../useSprayCuboid';

const mocks = vi.hoisted(() => ({ useThrelte: vi.fn() }));
vi.mock('@threlte/core', () => ({
    useThrelte: mocks.useThrelte,
    // Every T element renders nothing.
    T: new Proxy({}, { get: () => () => undefined })
}));

const GROUND_X = [-3, -1.5, 0, 1.5, 3];
const GROUND_Y = [-3, -1.5, 0, 1.5];
const OBJECT_OFFSETS = [
    [0, 0],
    [0.2, 0],
    [-0.2, 0],
    [0, 0.2],
    [0, -0.2],
    [0.1, 0.1]
];
const GROUND_POINT_COUNT = GROUND_X.length * GROUND_Y.length;
const OBJECT_POINT_COUNT = OBJECT_OFFSETS.length;
const BRUSH_RADIUS = 20;

let viewport: HTMLDivElement;
let canvas: HTMLCanvasElement;
let camera: OrthographicCamera;

beforeEach(() => {
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
        callback(0);
        return 1;
    });
    vi.stubGlobal('cancelAnimationFrame', vi.fn());
    // Threlte wraps the canvas in a viewport element; the orbit controls capture the pointer there.
    viewport = document.createElement('div');
    viewport.setPointerCapture = vi.fn();
    viewport.hasPointerCapture = () => true;
    viewport.releasePointerCapture = vi.fn();
    canvas = document.createElement('canvas');
    canvas.getBoundingClientRect = () => new DOMRect(0, 0, 400, 400);
    viewport.append(canvas);
    camera = createTopCamera();
    mocks.useThrelte.mockReturnValue({
        camera: { current: camera },
        dom: viewport,
        renderer: { domElement: canvas }
    });
});

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
});

/** Looks down −Z; spans [-4, 4] on x and y over 400 px: 50 px per meter, pixel (200, 200) is the origin. */
function createTopCamera(): OrthographicCamera {
    const topCamera = new OrthographicCamera(-4, 4, 4, -4, 0.1, 100);
    topCamera.position.set(0, 0, 10);
    topCamera.lookAt(0, 0, 0);
    topCamera.updateMatrixWorld();
    return topCamera;
}

/** A ground layer at z 0 over ±3 m, then one object cluster at z 1 around each given x. */
function createPoints(objectCenters: number[] = [0]): PointBatch {
    const positions: number[] = [];
    for (const x of GROUND_X) for (const y of GROUND_Y) positions.push(x, y, 0);
    for (const centerX of objectCenters) {
        for (const [x, y] of OBJECT_OFFSETS) positions.push(centerX + x, y, 1);
    }
    return { positions: new Float32Array(positions), count: positions.length / 3 } as PointBatch;
}

function createSpray(points?: PointBatch): SprayCuboid & { isErasing: boolean } {
    const selection = createSpraySelection();
    selection.setPoints(points);
    return {
        selection,
        brushRadius: BRUSH_RADIUS,
        isErasing: false,
        setErasing(isErasing: boolean) {
            this.isErasing = isErasing;
        },
        stepBrushRadius: vi.fn(),
        save: vi.fn(),
        clear: () => selection.clear()
    };
}

function pointer(type: string, clientX: number, clientY: number, init: MouseEventInit = {}) {
    const event = new MouseEvent(type, {
        bubbles: true,
        clientX,
        clientY,
        button: 0,
        buttons: 1,
        ...init
    });
    Object.defineProperty(event, 'pointerId', { value: 7 });
    return event;
}

function stroke(clientX = 200, clientY = 200, init: MouseEventInit = {}): void {
    canvas.dispatchEvent(pointer('pointerdown', clientX, clientY, init));
    canvas.dispatchEvent(pointer('pointermove', clientX, clientY, init));
    canvas.dispatchEvent(pointer('pointerup', clientX, clientY, init));
}

function getSelectedIndices(spray: SprayCuboid): number[] {
    return [...spray.selection.mask.keys()].filter((index) => spray.selection.mask[index]);
}

function range(start: number, count: number): number[] {
    return Array.from({ length: count }, (_, offset) => start + offset);
}

describe('SprayBrushTarget', () => {
    it('a stroke selects the object points under the brush', () => {
        const spray = createSpray(createPoints());
        render(SprayBrushTarget, { props: { spray } });

        stroke();

        expect(spray.selection.count).toBe(OBJECT_POINT_COUNT);
        expect(getSelectedIndices(spray)).toEqual(range(GROUND_POINT_COUNT, OBJECT_POINT_COUNT));
    });

    it('a drag selects the points along its path while the viewport holds the pointer', () => {
        const spray = createSpray(createPoints([0, 1]));
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        viewport.dispatchEvent(pointer('pointermove', 250, 200));
        viewport.dispatchEvent(pointer('pointerup', 250, 200, { buttons: 0 }));

        expect(getSelectedIndices(spray)).toEqual(
            range(GROUND_POINT_COUNT, 2 * OBJECT_POINT_COUNT)
        );
    });

    it('does not select points when the pointer moves with the left button up', () => {
        const spray = createSpray(createPoints([0, 1]));
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointermove', 200, 200, { buttons: 0 }));
        expect(spray.selection.count).toBe(0);

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        canvas.dispatchEvent(pointer('pointermove', 250, 200, { buttons: 0 }));

        expect(getSelectedIndices(spray)).toEqual(range(GROUND_POINT_COUNT, OBJECT_POINT_COUNT));
    });

    it('erasing removes points', () => {
        const spray = createSpray(createPoints());
        render(SprayBrushTarget, { props: { spray } });

        stroke();
        spray.setErasing(true);
        stroke();

        expect(spray.selection.count).toBe(0);
    });

    it('erasing switches mid-stroke', () => {
        const spray = createSpray(createPoints());
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        expect(spray.selection.count).toBe(OBJECT_POINT_COUNT);
        spray.setErasing(true);
        canvas.dispatchEvent(pointer('pointermove', 200, 200));
        canvas.dispatchEvent(pointer('pointerup', 200, 200));

        expect(spray.selection.count).toBe(0);
    });

    it('Shift + drag leaves the camera alone and selects nothing', () => {
        const spray = createSpray(createPoints());
        render(SprayBrushTarget, { props: { spray } });

        stroke(200, 200, { shiftKey: true });

        expect(viewport.setPointerCapture).not.toHaveBeenCalled();
        expect(spray.selection.count).toBe(0);
    });

    it('a stroke without points does nothing', () => {
        const spray = createSpray();
        render(SprayBrushTarget, { props: { spray } });

        expect(() => stroke()).not.toThrow();
        expect(spray.selection.points).toBeUndefined();
        expect(spray.selection.count).toBe(0);
    });

    it('registers no window key listener', () => {
        const addEventListener = vi.spyOn(window, 'addEventListener');
        const spray = createSpray(createPoints());

        render(SprayBrushTarget, { props: { spray } });
        render(SprayBrushTarget, { props: { spray } });

        expect(addEventListener).not.toHaveBeenCalledWith('keydown', expect.anything());
        expect(addEventListener).not.toHaveBeenCalledWith(
            'keydown',
            expect.anything(),
            expect.anything()
        );
    });

    it('selects clusters crossed between animation frames', () => {
        const frames: FrameRequestCallback[] = [];
        vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
            frames.push(callback);
            return frames.length;
        });
        const spray = createSpray(createPoints([0, 1, 2]));
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        viewport.dispatchEvent(pointer('pointermove', 250, 200));
        viewport.dispatchEvent(pointer('pointermove', 300, 200));
        viewport.dispatchEvent(pointer('pointerup', 300, 200, { buttons: 0 }));

        expect(frames).toHaveLength(1);
        expect(getSelectedIndices(spray)).toEqual(
            range(GROUND_POINT_COUNT, 3 * OBJECT_POINT_COUNT)
        );
    });

    it('selects clusters along a zigzag within one animation frame', () => {
        vi.stubGlobal('requestAnimationFrame', () => 1);
        const spray = createSpray(createPoints([0, 1, 2]));
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        viewport.dispatchEvent(pointer('pointermove', 300, 200));
        viewport.dispatchEvent(pointer('pointermove', 200, 200));
        viewport.dispatchEvent(pointer('pointerup', 200, 200, { buttons: 0 }));

        expect(getSelectedIndices(spray)).toEqual(
            range(GROUND_POINT_COUNT, 3 * OBJECT_POINT_COUNT)
        );
    });

    it('erases the path it crossed while E was held, when E is released before the frame', () => {
        const spray = createSpray(createPoints([0, 1, 2]));
        render(SprayBrushTarget, { props: { spray } });
        stroke(250, 200);
        vi.stubGlobal('requestAnimationFrame', () => 1);
        spray.setErasing(true);

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        viewport.dispatchEvent(pointer('pointermove', 300, 200));
        spray.setErasing(false);
        viewport.dispatchEvent(pointer('pointerup', 300, 200, { buttons: 0 }));

        expect(getSelectedIndices(spray)).toEqual(
            range(GROUND_POINT_COUNT + 2 * OBJECT_POINT_COUNT, OBJECT_POINT_COUNT)
        );
    });

    it('does not replay a path recorded on the previous point batch', () => {
        const frames: FrameRequestCallback[] = [];
        vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
            frames.push(callback);
            return frames.length;
        });
        const spray = createSpray(createPoints([0, 1, 2]));
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        viewport.dispatchEvent(pointer('pointermove', 300, 200));
        spray.selection.setPoints(createPoints([0, 1, 2]));
        frames[0](0);

        expect(getSelectedIndices(spray)).toEqual(
            range(GROUND_POINT_COUNT + 2 * OBJECT_POINT_COUNT, OBJECT_POINT_COUNT)
        );
    });

    it('a stroke selects the object points under the brush of a perspective camera', () => {
        const perspective = new PerspectiveCamera(90, 1, 0.1, 100);
        perspective.position.set(0, 0, 10);
        perspective.lookAt(0, 0, 0);
        perspective.updateMatrixWorld();
        mocks.useThrelte.mockReturnValue({
            camera: { current: perspective },
            dom: viewport,
            renderer: { domElement: canvas }
        });
        const spray = createSpray(createPoints());
        render(SprayBrushTarget, { props: { spray } });

        stroke();

        expect(getSelectedIndices(spray)).toEqual(range(GROUND_POINT_COUNT, OBJECT_POINT_COUNT));
    });

    it('selects clusters up to the pointer release', () => {
        const spray = createSpray(createPoints([0, 1, 2]));
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        viewport.dispatchEvent(pointer('pointerup', 300, 200, { buttons: 0 }));

        expect(getSelectedIndices(spray)).toEqual(
            range(GROUND_POINT_COUNT, 3 * OBJECT_POINT_COUNT)
        );
    });

    it('estimates the ground again after the points change during a stroke', () => {
        const positions = Array.from({ length: 20 }, (_, index) => (index - 10) * 0.1).flatMap(
            (x) => [x, 0, 5]
        );
        const raised = {
            positions: new Float32Array(positions),
            count: 20
        } as PointBatch;
        const spray = createSpray(raised);
        render(SprayBrushTarget, { props: { spray } });

        canvas.dispatchEvent(pointer('pointerdown', 200, 200));
        expect(spray.selection.count).toBe(0);
        spray.selection.setPoints(createPoints());
        viewport.dispatchEvent(pointer('pointermove', 200, 200));

        expect(getSelectedIndices(spray)).toEqual(range(GROUND_POINT_COUNT, OBJECT_POINT_COUNT));
    });

    it('the next stroke uses the moved camera', () => {
        const spray = createSpray(createPoints([0, 1]));
        render(SprayBrushTarget, { props: { spray } });
        stroke();
        spray.clear();

        camera.position.x += 1;
        camera.updateMatrixWorld();
        stroke();

        expect(getSelectedIndices(spray)).toEqual(
            range(GROUND_POINT_COUNT + OBJECT_POINT_COUNT, OBJECT_POINT_COUNT)
        );
    });
});
