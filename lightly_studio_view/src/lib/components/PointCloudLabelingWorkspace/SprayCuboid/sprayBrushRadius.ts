/** Radius of the spray brush, in screen pixels. */
export const SPRAY_BRUSH_RADIUS = { initial: 20, min: 5, max: 100, step: 5 } as const;

/** The radius within the limits; the initial radius when the value is not a finite number. */
export function clampBrushRadius(radius: number): number {
    if (!Number.isFinite(radius)) return SPRAY_BRUSH_RADIUS.initial;
    return Math.min(SPRAY_BRUSH_RADIUS.max, Math.max(SPRAY_BRUSH_RADIUS.min, radius));
}

/** The radius one step larger (1) or smaller (-1), kept within the limits. */
export function stepBrushRadius(radius: number, direction: 1 | -1): number {
    return clampBrushRadius(clampBrushRadius(radius) + direction * SPRAY_BRUSH_RADIUS.step);
}
