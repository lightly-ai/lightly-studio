import { describe, expect, it } from 'vitest';
import { orderMaskChanges, type MaskChange } from './orderMaskChanges';
import type { PixelMask } from './types';

const maskFromBits = (bits: string): PixelMask => Uint8Array.from(bits, Number);

const change = (id: string, before: string | null, after: string | null): MaskChange => ({
    id,
    before: before === null ? null : maskFromBits(before),
    after: after === null ? null : maskFromBits(after)
});
const orderedIds = (changes: MaskChange[]) => orderMaskChanges(changes).map((c) => c.id);

describe('orderMaskChanges', () => {
    it('puts annotations that gain pixels first, then those that only lose, then deletes', () => {
        const ids = orderedIds([
            change('gone', '0100', null),
            change('trimmed', '0110', '0010'),
            change('target', '1000', '1100')
        ]);

        expect(ids).toEqual(['target', 'trimmed', 'gone']);
    });

    it('counts a created annotation as gaining pixels', () => {
        const ids = orderedIds([
            change('trimmed', '0110', '0010'),
            change('created', null, '1000')
        ]);

        expect(ids).toEqual(['created', 'trimmed']);
    });

    it('orders the undo of a stroke: trimmed restored before the target loses', () => {
        const ids = orderedIds([
            change('target', '1100', '1000'),
            change('trimmed', '0010', '0110')
        ]);

        expect(ids).toEqual(['trimmed', 'target']);
    });

    it('counts an annotation that gains and loses as gaining', () => {
        const ids = orderedIds([change('loser', '0110', '0010'), change('both', '1100', '0110')]);

        expect(ids).toEqual(['both', 'loser']);
    });

    it('keeps the input order within a group', () => {
        const ids = orderedIds([
            change('delete-b', '1000', null),
            change('lose-b', '1100', '1000'),
            change('gain-b', '0000', '0001'),
            change('delete-a', '0100', null),
            change('lose-a', '0110', '0100'),
            change('gain-a', '0000', '0010')
        ]);

        expect(ids).toEqual(['gain-b', 'gain-a', 'lose-b', 'lose-a', 'delete-b', 'delete-a']);
    });
});
