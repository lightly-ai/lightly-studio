import { ArrowHelper, Vector3 } from 'three';
import { describe, expect, it } from 'vitest';
import { setHeadingArrowOpacity } from './headingArrowOpacity';

const getMaterials = (arrow: ArrowHelper) => [arrow.line.material, arrow.cone.material];

describe('setHeadingArrowOpacity', () => {
    it('fades the line and the cone of the arrow', () => {
        const arrow = new ArrowHelper(new Vector3(1, 0, 0), new Vector3(), 1);

        setHeadingArrowOpacity(arrow, 0.4);

        for (const material of getMaterials(arrow)) {
            expect(material).toMatchObject({ opacity: 0.4, transparent: true });
        }
    });

    it('draws a fully opaque arrow without transparency', () => {
        const arrow = new ArrowHelper(new Vector3(1, 0, 0), new Vector3(), 1);
        setHeadingArrowOpacity(arrow, 0.4);

        setHeadingArrowOpacity(arrow, 1);

        for (const material of getMaterials(arrow)) {
            expect(material).toMatchObject({ opacity: 1, transparent: false });
        }
    });
});
