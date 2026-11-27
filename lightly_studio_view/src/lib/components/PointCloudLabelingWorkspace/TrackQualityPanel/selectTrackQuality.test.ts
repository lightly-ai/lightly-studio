import { describe, expect, it } from 'vitest';
import { selectTrackQuality } from './selectTrackQuality';
import { createQuality, createTrack } from './trackQualityFixtures';

const tracks = [
    createTrack({ object_track_id: 't0', annotationIds: ['a-gt-0'], annotation_source_id: 'gt' }),
    createTrack()
];
const quality = [
    createQuality({ annotation_source_id: 'gt' }),
    createQuality({ annotation_source_id: 'pred' })
];

describe('selectTrackQuality', () => {
    it('returns none without a selected cuboid', () => {
        expect(selectTrackQuality({ selectedCuboidId: null, tracks, quality })).toEqual({
            kind: 'none'
        });
    });

    it('returns untracked for a cuboid outside every track', () => {
        expect(selectTrackQuality({ selectedCuboidId: 'other', tracks, quality }).kind).toBe(
            'untracked'
        );
    });

    it('matches quality by track and annotation source', () => {
        expect(selectTrackQuality({ selectedCuboidId: 'a-pred-3', tracks, quality })).toMatchObject(
            { kind: 'track', quality: { annotation_source_id: 'pred' } }
        );
    });

    it('returns the track without quality when none matches', () => {
        const result = selectTrackQuality({ selectedCuboidId: 'a-pred-3', tracks, quality: [] });
        expect(result).toMatchObject({ kind: 'track', quality: undefined });
    });
});
