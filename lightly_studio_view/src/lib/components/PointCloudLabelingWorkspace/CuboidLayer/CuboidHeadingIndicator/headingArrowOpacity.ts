import type { ArrowHelper, Material } from 'three';

/**
 * Sets the opacity of the line and the cone of a heading arrow.
 *
 * @param arrow - The heading arrow of a cuboid.
 * @param opacity - Opacity from 0 to 1. At 1, the arrow is drawn without transparency.
 * @returns Nothing.
 */
export function setHeadingArrowOpacity(arrow: ArrowHelper, opacity: number): void {
    const materials: Material[] = [arrow.line.material, arrow.cone.material].flat();
    for (const material of materials) {
        material.opacity = opacity;
        material.transparent = opacity < 1;
    }
}
