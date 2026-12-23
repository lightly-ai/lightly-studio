import { describe, expect, it, vi } from 'vitest';
import { unscale, type ScaleIndependentElement } from './unscale';

interface FakeMatrix {
    scale: number;
    e: number;
    f: number;
    inverse: () => FakeMatrix;
    multiply: (other: FakeMatrix) => FakeMatrix;
}

// jsdom does not implement SVG matrices. This one has a uniform scale and a translation.
const createMatrix = (scale: number, e = 0, f = 0): FakeMatrix => ({
    scale,
    e,
    f,
    inverse: () => createMatrix(1 / scale, -e / scale, -f / scale),
    multiply: (other) => createMatrix(scale * other.scale, scale * other.e + e, scale * other.f + f)
});

const CONTAINER_SCALE = 2;
const PARENT_SCALE = 8;

const setup = (parentMatrix: FakeMatrix | null) => {
    const transform = { setMatrix: vi.fn() };
    const appendItem = vi.fn();
    const element = {
        transform: { baseVal: { appendItem } },
        parentNode: { getScreenCTM: () => parentMatrix }
    } as unknown as ScaleIndependentElement;
    const svgContainer = {
        createSVGTransform: () => transform,
        getScreenCTM: () => createMatrix(CONTAINER_SCALE, 10, 20)
    } as unknown as SVGSVGElement;
    return { element, svgContainer, transform, appendItem };
};

describe('unscale', () => {
    it('cancels the scale of the parent relative to the container, without a translation', () => {
        const { element, svgContainer, transform } = setup(createMatrix(PARENT_SCALE, 30, 40));

        unscale(element, svgContainer);

        expect(transform.setMatrix).toHaveBeenCalledExactlyOnceWith(
            expect.objectContaining({ scale: CONTAINER_SCALE / PARENT_SCALE, e: 0, f: 0 })
        );
    });

    it('reuses one transform for repeated calls', () => {
        const { element, svgContainer, transform, appendItem } = setup(createMatrix(PARENT_SCALE));

        unscale(element, svgContainer);
        unscale(element, svgContainer);

        expect(appendItem).toHaveBeenCalledExactlyOnceWith(transform);
        expect(transform.setMatrix).toHaveBeenCalledTimes(2);
    });

    it('keeps the transform unchanged when the parent is not rendered', () => {
        const { element, svgContainer, transform } = setup(null);

        unscale(element, svgContainer);

        expect(transform.setMatrix).not.toHaveBeenCalled();
    });
});
