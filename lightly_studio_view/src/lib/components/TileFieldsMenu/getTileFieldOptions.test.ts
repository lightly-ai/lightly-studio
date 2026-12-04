import { describe, expect, it } from 'vitest';
import { filterTileFieldGroups, getShownOptions, getTileFieldOptions } from './getTileFieldOptions';

const tags = [
    { tag_id: 't1', name: 'train' },
    { tag_id: 't2', name: 'night_review' }
];
const sources = [
    { id: 's1', name: 'ground_truth' },
    { id: 's2', name: 'model_v1' }
];
const groups = getTileFieldOptions({ tags, sources, metadataKeys: ['night', 'location'] });

const labelsOf = (fieldGroups: ReturnType<typeof getTileFieldOptions>) =>
    fieldGroups.map((group) => [group.label, group.options.map((option) => option.label)]);

describe('getTileFieldOptions', () => {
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
        expect(labelsOf(getTileFieldOptions({ tags: [], sources: [], metadataKeys: [] }))).toEqual([
            ['Image', ['Filename']],
            ['Tags', ['All tags']],
            ['Annotations', ['Classifications', 'Object classes']]
        ]);
    });
});

describe('getShownOptions', () => {
    it('returns the options of the ids that still exist, in option order', () => {
        const shown = getShownOptions(['metadata:location', 'tag:gone', 'classes'], groups);

        expect(shown.map((option) => option.id)).toEqual(['classes', 'metadata:location']);
    });
});

describe('filterTileFieldGroups', () => {
    it('keeps options whose name contains the query, in any case, across groups', () => {
        expect(labelsOf(filterTileFieldGroups(groups, ' NIGHT '))).toEqual([
            ['Tags', ['night_review']],
            ['Metadata', ['night']]
        ]);
    });

    it('returns every group for an empty query and none when nothing matches', () => {
        expect(filterTileFieldGroups(groups, '')).toEqual(groups);
        expect(filterTileFieldGroups(groups, 'zebra')).toEqual([]);
    });
});
