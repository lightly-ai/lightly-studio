// Brush size is the brush diameter in image pixels.
export const MIN_BRUSH_SIZE = 1;
export const MAX_BRUSH_SIZE = 500;
export const DEFAULT_BRUSH_SIZE = 100;

export const clampBrushSize = (size: number): number =>
    Math.min(MAX_BRUSH_SIZE, Math.max(MIN_BRUSH_SIZE, Math.round(size)));
