import { describe, expect, it } from 'vitest';
import { highlightCuboidColor, resolveCuboidColor } from './cuboidColors';

describe('resolveCuboidColor', () => {
    const annotationClasses = [
        { id: 'car', name: 'Car', color: '#ff0000' },
        { id: 'truck', name: 'Truck', color: '#00ff00' }
    ];

    it('returns the color of the annotation class', () => {
        expect(resolveCuboidColor(annotationClasses, 'truck')).toBe('#00ff00');
    });

    it('returns white for an unknown annotation class', () => {
        expect(resolveCuboidColor(annotationClasses, 'unknown')).toBe('#ffffff');
    });
});

describe('highlightCuboidColor', () => {
    it.each([
        { state: 'idle', isSelected: false, isHovered: false, whiteShare: 0 },
        { state: 'hovered', isSelected: false, isHovered: true, whiteShare: 0.2 },
        { state: 'selected', isSelected: true, isHovered: false, whiteShare: 0.5 },
        { state: 'selected and hovered', isSelected: true, isHovered: true, whiteShare: 0.5 }
    ])('mixes $whiteShare white into a cuboid that is $state', (testCase) => {
        const color = highlightCuboidColor('#ff0000', testCase.isSelected, testCase.isHovered);

        expect(color.r).toBeCloseTo(1);
        expect(color.g).toBeCloseTo(testCase.whiteShare);
        expect(color.b).toBeCloseTo(testCase.whiteShare);
    });
});
