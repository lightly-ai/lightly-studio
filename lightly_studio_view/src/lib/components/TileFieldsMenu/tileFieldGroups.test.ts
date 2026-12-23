import { describe, expect, it } from 'vitest';
import type { TileFieldId } from '#lib/utils/index.ts';
import {
    getImageTileFieldGroups,
    getOptionsForFieldIds,
    isChangedFromDefault
} from './tileFieldGroups';

const tags = [
    { tag_id: 't1', name: 'train' },
    { tag_id: 't2', name: 'night_review' }
];
const collectionIdToName = { s1: 'ground_truth', s2: 'model_v1' };
const groups = getImageTileFieldGroups({
    tags,
    collectionIdToName,
    metadataKeys: ['night', 'location']
});

const labelsOf = (fieldGroups: ReturnType<typeof getImageTileFieldGroups>) =>
    fieldGroups.map((group) => [group.label, group.options.map((option) => option.label)]);

describe('getImageTileFieldGroups', () => {
    it('groups the filename, tags, annotations and metadata, each led by its "all" rows', () => {
        expect(labelsOf(groups)).toEqual([
            ['Image', ['Filename']],
            ['Tags', ['All tags', 'train', 'night_review']],
            ['Annotations', ['Classifications', 'Object classes', 'ground_truth', 'model_v1']],
            ['Metadata', ['night', 'location']]
        ]);
        expect(groups[2].options.map(({ id, kind }) => [id, kind])).toEqual([
            ['classifications', 'class'],
            ['classes', 'class'],
            ['source:s1', 'source'],
            ['source:s2', 'source']
        ]);
        expect(groups[1].options[1]).toEqual({ id: 'tag:t1', label: 'train', kind: 'tag' });
        expect(groups[3].options[1].id).toBe('metadata:location');
    });

    it('drops the Metadata group when empty but keeps the "all" rows', () => {
        expect(
            labelsOf(
                getImageTileFieldGroups({ tags: [], collectionIdToName: {}, metadataKeys: [] })
            )
        ).toEqual([
            ['Image', ['Filename']],
            ['Tags', ['All tags']],
            ['Annotations', ['Classifications', 'Object classes']]
        ]);
    });
});

describe('getOptionsForFieldIds', () => {
    it('returns the options of the ids that still exist, in option order', () => {
        const shown = getOptionsForFieldIds(['metadata:location', 'tag:gone', 'classes'], groups);

        expect(shown.map((option) => option.id)).toEqual(['classes', 'metadata:location']);
    });
});

describe('isChangedFromDefault', () => {
    const grid = { groups, defaultFieldIds: ['classifications', 'tag:t1'] as TileFieldId[] };

    it('compares the fields with a row, in any order', () => {
        expect(isChangedFromDefault(['tag:t1', 'classifications'], grid)).toBe(false);
        expect(isChangedFromDefault(['tag:t1', 'classifications', 'tag:gone'], grid)).toBe(false);
        expect(isChangedFromDefault(['tag:t1'], grid)).toBe(true);
        expect(isChangedFromDefault(['tag:t1', 'classes'], grid)).toBe(true);
        expect(isChangedFromDefault([], grid)).toBe(true);
    });
});
