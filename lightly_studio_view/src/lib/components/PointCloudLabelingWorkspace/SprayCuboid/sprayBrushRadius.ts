/** Radius of the spray brush, in screen pixels. */
export const SPRAY_BRUSH_RADIUS = { initial: 20, min: 5, max: 100, step: 5 } as const;

/** The radius one step larger (1) or smaller (-1), kept within the limits. */
export function stepBrushRadius(radius: number, direction: 1 | -1): number {
    const current = Number.isFinite(radius) ? radius : SPRAY_BRUSH_RADIUS.initial;
    const stepped = current + direction * SPRAY_BRUSH_RADIUS.step;
    return Math.min(SPRAY_BRUSH_RADIUS.max, Math.max(SPRAY_BRUSH_RADIUS.min, stepped));
}
