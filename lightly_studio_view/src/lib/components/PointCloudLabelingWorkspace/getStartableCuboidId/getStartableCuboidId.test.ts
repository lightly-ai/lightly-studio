import { describe, expect, it } from 'vitest';
import { getStartableCuboidId } from './getStartableCuboidId';

type Params = Parameters<typeof getStartableCuboidId>[0];

const untracked = {
    sample_id: 'cuboid-1',
    annotation_collection_id: 'ground-truth',
    object_track_id: null,
    cuboid_3d_details: {}
} as Params['annotations'][number];
const defaultParams: Params = {
    annotations: [untracked],
    selectedCuboidId: 'cuboid-1',
    isEditingMode: true,
    isLocked: () => false
};

describe('getStartableCuboidId', () => {
    it('returns the selected untracked cuboid', () => {
        expect(getStartableCuboidId(defaultParams)).toBe('cuboid-1');
    });

    it.each<[string, Partial<Params>]>([
        ['is locked', { isLocked: ({ sample_id }) => sample_id === 'cuboid-1' }],
        ['has a track', { annotations: [{ ...untracked, object_track_id: 'track-1' }] }],
        ['is not a cuboid', { annotations: [{ ...untracked, cuboid_3d_details: null }] }],
        ['is not selected', { selectedCuboidId: null }],
        ['is not editable outside edit mode', { isEditingMode: false }]
    ])('returns null when the annotation %s', (_reason, params) => {
        expect(getStartableCuboidId({ ...defaultParams, ...params })).toBeNull();
    });
});
