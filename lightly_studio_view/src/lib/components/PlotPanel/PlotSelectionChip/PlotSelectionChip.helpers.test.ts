import { describe, expect, it } from 'vitest';
import { getPointHint } from './PlotSelectionChip.helpers';

describe('getPointHint', () => {
    it('returns null when nothing is hovered', () => {
        expect(
            getPointHint({
                hoveredSampleId: null,
                isHoveredOpenable: true,
                pickedSampleIds: ['a'],
                canPick: true
            })
        ).toBeNull();
    });

    it.each([
        { hoveredSampleId: 'a', pickedSampleIds: [], pickVerb: 'pick' },
        { hoveredSampleId: 'b', pickedSampleIds: ['a'], pickVerb: 'add' },
        { hoveredSampleId: 'a', pickedSampleIds: ['a'], pickVerb: 'remove' }
    ])(
        'returns open and $pickVerb for $hoveredSampleId over $pickedSampleIds',
        ({ hoveredSampleId, pickedSampleIds, pickVerb }) => {
            expect(
                getPointHint({
                    hoveredSampleId,
                    isHoveredOpenable: true,
                    pickedSampleIds,
                    canPick: true
                })
            ).toEqual({ canOpen: true, pickVerb });
        }
    );

    it('returns only the pick verb for a point that cannot open', () => {
        expect(
            getPointHint({
                hoveredSampleId: 'a',
                isHoveredOpenable: false,
                pickedSampleIds: [],
                canPick: true
            })
        ).toEqual({ canOpen: false, pickVerb: 'pick' });
    });

    it('returns only open when picking does not work', () => {
        expect(
            getPointHint({
                hoveredSampleId: 'a',
                isHoveredOpenable: true,
                pickedSampleIds: [],
                canPick: false
            })
        ).toEqual({ canOpen: true, pickVerb: null });
    });

    it('returns null when the point can neither open nor be picked', () => {
        expect(
            getPointHint({
                hoveredSampleId: 'a',
                isHoveredOpenable: false,
                pickedSampleIds: [],
                canPick: false
            })
        ).toBeNull();
    });
});
