import type { MaskStroke, PixelMask } from './types';

export interface ApplyStrokeParams {
    stroke: MaskStroke;
    target: { id: string; isNew: boolean };
    /** Current mask of each segmentation annotation of the sample; the target too unless it is new. */
    masks: ReadonlyMap<string, PixelMask>;
    lockedIds: ReadonlySet<string>;
    trimsOthers: boolean;
}

export type StrokeResult =
    | { kind: 'none' }
    | { kind: 'invalid' }
    /** The new mask of each changed annotation; null deletes it. */
    | { kind: 'changed'; after: Map<string, PixelMask | null> };

const NONE: StrokeResult = { kind: 'none' };
const INVALID: StrokeResult = { kind: 'invalid' };

export function applyStroke(params: ApplyStrokeParams): StrokeResult {
    return params.stroke.mode === 'add' ? applyAdd(params) : applyRemove(params);
}

function applyAdd({
    stroke,
    target,
    masks,
    lockedIds,
    trimsOthers
}: ApplyStrokeParams): StrokeResult {
    if (cannotAddTo(target, masks, lockedIds)) return NONE;

    const pixels = withoutLockedPixels(stroke.pixels, masks, lockedIds);
    if (!hasSetPixel(pixels)) return target.isNew ? INVALID : NONE;

    const after = new Map<string, PixelMask | null>();
    const targetMask = masks.get(target.id) ?? new Uint8Array(stroke.pixels.length);
    const newTargetMask = union(targetMask, pixels);
    const targetChanged = target.isNew || !areEqual(targetMask, newTargetMask);
    if (targetChanged) {
        after.set(target.id, newTargetMask);
    }
    if (trimsOthers) {
        const unlockedOthers = [...masks].filter(([id]) => id !== target.id && !lockedIds.has(id));
        for (const [id, trimmed] of trimmedMasks(unlockedOthers, pixels)) after.set(id, trimmed);
    }

    return after.size > 0 ? { kind: 'changed', after } : NONE;
}

function cannotAddTo(
    target: ApplyStrokeParams['target'],
    masks: ReadonlyMap<string, PixelMask>,
    lockedIds: ReadonlySet<string>
): boolean {
    const hasNoCurrentMask = !target.isNew && !masks.has(target.id);
    return lockedIds.has(target.id) || hasNoCurrentMask;
}

function trimmedMasks(masks: [string, PixelMask][], pixels: PixelMask): [string, PixelMask][] {
    const result: [string, PixelMask][] = [];
    for (const [id, mask] of masks) {
        const trimmed = subtract(mask, pixels);
        if (!areEqual(mask, trimmed)) result.push([id, trimmed]);
    }
    return result;
}

function applyRemove({ stroke, target, masks, lockedIds }: ApplyStrokeParams): StrokeResult {
    const isEraser = stroke.tool === 'eraser';
    if (!isEraser && lockedIds.has(target.id)) return NONE;

    const targetMask = masks.get(target.id);
    if (targetMask === undefined) return NONE;

    const newTargetMask = subtract(targetMask, stroke.pixels);
    if (areEqual(targetMask, newTargetMask)) return NONE;

    if (!hasSetPixel(newTargetMask)) {
        return isEraser ? changed(target.id, null) : INVALID;
    }
    return changed(target.id, newTargetMask);
}

function changed(id: string, mask: PixelMask | null): StrokeResult {
    return { kind: 'changed', after: new Map([[id, mask]]) };
}

function withoutLockedPixels(
    pixels: PixelMask,
    masks: ReadonlyMap<string, PixelMask>,
    lockedIds: ReadonlySet<string>
): PixelMask {
    let result = pixels;
    for (const id of lockedIds) {
        const lockedMask = masks.get(id);
        if (lockedMask !== undefined) result = subtract(result, lockedMask);
    }
    return result;
}

function subtract(mask: PixelMask, removed: PixelMask): PixelMask {
    return mask.map((value, index) => (removed[index] ? 0 : value));
}

function union(a: PixelMask, b: PixelMask): PixelMask {
    return a.map((value, index) => (value || b[index] ? 1 : 0));
}

function hasSetPixel(mask: PixelMask): boolean {
    return mask.some((value) => value !== 0);
}

function areEqual(a: PixelMask, b: PixelMask): boolean {
    return a.every((value, index) => value === b[index]);
}
