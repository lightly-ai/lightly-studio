import { ArrowHelper, Vector3, type Material } from 'three';
import { describe, expect, it } from 'vitest';
import { setHeadingArrowOpacity } from './headingArrowOpacity';

const getMaterials = (arrow: ArrowHelper): Material[] =>
    [arrow.line.material, arrow.cone.material].flat();

const getVersions = (arrow: ArrowHelper) => getMaterials(arrow).map((material) => material.version);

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

    it('rebuilds the shaders when the transparency changes', () => {
        const arrow = new ArrowHelper(new Vector3(1, 0, 0), new Vector3(), 1);
        const versionsBefore = getVersions(arrow);

        setHeadingArrowOpacity(arrow, 0.4);

        expect(getVersions(arrow)).toEqual(versionsBefore.map((version) => version + 1));
    });

    it('keeps the shaders when the arrow stays transparent', () => {
        const arrow = new ArrowHelper(new Vector3(1, 0, 0), new Vector3(), 1);
        setHeadingArrowOpacity(arrow, 0.4);
        const versionsBefore = getVersions(arrow);

        setHeadingArrowOpacity(arrow, 0.6);

        expect(getVersions(arrow)).toEqual(versionsBefore);
    });
});
