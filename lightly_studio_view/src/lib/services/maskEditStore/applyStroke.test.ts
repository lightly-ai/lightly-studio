import { describe, expect, it } from 'vitest';
import { applyStroke, type ApplyStrokeParams, type StrokeResult } from './applyStroke';
import type { MaskStroke, PixelMask } from './types';

const maskFromBits = (bits: string): PixelMask => Uint8Array.from(bits, Number);
const asString = (mask: PixelMask | null) => (mask === null ? null : Array.from(mask).join(''));

const brush = (bits: string): MaskStroke => ({
    tool: 'brush',
    mode: 'add',
    pixels: maskFromBits(bits)
});
const eraser = (bits: string): MaskStroke => ({
    tool: 'eraser',
    mode: 'remove',
    pixels: maskFromBits(bits)
});
const slic = (mode: 'add' | 'remove', bits: string): MaskStroke => ({
    tool: 'slic',
    mode,
    pixels: maskFromBits(bits)
});

interface ParamsInput {
    stroke: MaskStroke;
    target: string;
    masks: Record<string, string>;
    locked?: string[];
    isNew?: boolean;
    trimsOthers?: boolean;
}

function params(input: ParamsInput): ApplyStrokeParams {
    return {
        stroke: input.stroke,
        target: { id: input.target, isNew: input.isNew ?? false },
        masks: new Map(Object.entries(input.masks).map(([id, bits]) => [id, maskFromBits(bits)])),
        lockedIds: new Set(input.locked ?? []),
        trimsOthers: input.trimsOthers ?? true
    };
}

function bits(result: StrokeResult) {
    if (result.kind !== 'changed') throw new Error(`Expected changed, got ${result.kind}`);
    return Object.fromEntries([...result.after].map(([id, mask]) => [id, asString(mask)]));
}

describe('applyStroke', () => {
    it('sets the stroke in the target and clears it in unlocked others', () => {
        const result = applyStroke(
            params({
                stroke: brush('0110'),
                target: 'a',
                masks: { a: '1000', b: '0011', c: '0100' },
                locked: ['c']
            })
        );
        expect(bits(result)).toEqual({ a: '1010', b: '0001' });
    });

    it('reports a new annotation that locks cover entirely as invalid', () => {
        const result = applyStroke(
            params({
                stroke: brush('0100'),
                target: 'new',
                isNew: true,
                masks: { c: '0100' },
                locked: ['c']
            })
        );
        expect(result).toEqual({ kind: 'invalid' });
    });

    it('creates a new annotation from the stroke without locked pixels', () => {
        const result = applyStroke(
            params({
                stroke: brush('0110'),
                target: 'new',
                isNew: true,
                masks: { c: '0100' },
                locked: ['c']
            })
        );
        expect(bits(result)).toEqual({ new: '0010' });
    });

    it('changes nothing when locks cover the stroke on an existing annotation', () => {
        const result = applyStroke(
            params({
                stroke: brush('0100'),
                target: 'a',
                masks: { a: '1000', c: '0100' },
                locked: ['c']
            })
        );
        expect(result).toEqual({ kind: 'none' });
    });

    it('changes nothing for a brush or SLIC add on a locked target', () => {
        for (const stroke of [brush('0100'), slic('add', '0100')]) {
            const result = applyStroke(
                params({
                    stroke,
                    target: 'a',
                    masks: { a: '1000' },
                    locked: ['a']
                })
            );
            expect(result).toEqual({ kind: 'none' });
        }
    });

    it('changes nothing when the target already has the pixels and no other does', () => {
        const result = applyStroke(
            params({ stroke: brush('0100'), target: 'a', masks: { a: '0110', b: '1001' } })
        );
        expect(result).toEqual({ kind: 'none' });
    });

    it('erases a locked target with the eraser', () => {
        const result = applyStroke(
            params({ stroke: eraser('0100'), target: 'a', masks: { a: '0110' }, locked: ['a'] })
        );
        expect(bits(result)).toEqual({ a: '0010' });
    });

    it('changes nothing for a SLIC remove on a locked target', () => {
        const result = applyStroke(
            params({
                stroke: slic('remove', '0100'),
                target: 'a',
                masks: { a: '0110' },
                locked: ['a']
            })
        );
        expect(result).toEqual({ kind: 'none' });
    });

    it('changes nothing when a remove hits no pixel of the target', () => {
        const result = applyStroke(
            params({ stroke: eraser('1000'), target: 'a', masks: { a: '0110' } })
        );
        expect(result).toEqual({ kind: 'none' });
    });

    it('deletes the target when the eraser empties it', () => {
        const result = applyStroke(
            params({ stroke: eraser('0110'), target: 'a', masks: { a: '0110', b: '1000' } })
        );
        expect(bits(result)).toEqual({ a: null });
    });

    it('reports a SLIC remove that empties the target as invalid', () => {
        const result = applyStroke(
            params({
                stroke: slic('remove', '0110'),
                target: 'a',
                masks: { a: '0110' }
            })
        );
        expect(result).toEqual({ kind: 'invalid' });
    });

    it('keeps an annotation that the trim empties, with an empty mask', () => {
        const result = applyStroke(
            params({ stroke: brush('0110'), target: 'a', masks: { a: '1000', b: '0100' } })
        );
        expect(bits(result)).toEqual({ a: '1110', b: '0000' });
    });

    it('trims nothing when trimsOthers is false', () => {
        const result = applyStroke(
            params({
                stroke: brush('0110'),
                target: 'a',
                masks: { a: '1000', b: '0100' },
                trimsOthers: false
            })
        );
        expect(bits(result)).toEqual({ a: '1110' });
    });

    it('changes nothing when an existing target has no current mask', () => {
        const result = applyStroke(
            params({ stroke: brush('0110'), target: 'x', masks: { b: '0100' } })
        );
        expect(result).toEqual({ kind: 'none' });
    });

    it('never changes annotations that are not in masks', () => {
        const input = params({
            stroke: brush('0110'),
            target: 'a',
            masks: { a: '1000', b: '0100' },
            locked: ['ghost', 'other']
        });
        const result = applyStroke(input);
        expect(Object.keys(bits(result))).toEqual(['a', 'b']);
    });

    it('never mutates the inputs', () => {
        const input = params({
            stroke: brush('0110'),
            target: 'a',
            masks: { a: '1000', b: '0100' }
        });
        applyStroke(input);
        expect(asString(input.masks.get('a')!)).toBe('1000');
        expect(asString(input.masks.get('b')!)).toBe('0100');
        expect(asString(input.stroke.pixels)).toBe('0110');
    });
});
