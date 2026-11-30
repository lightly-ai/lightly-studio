import { describe, expect, it } from 'vitest';
import {
    filterTileFieldGroups,
    getShowingGroup,
    getAnnotationTileFieldOptions,
    getShownTileFields,
    getTileFieldOptions
} from './getTileFieldOptions';

const tags = [
    { tag_id: 't1', name: 'train' },
    { tag_id: 't2', name: 'night_review' }
];
const sources = [
    { id: 's1', name: 'ground_truth' },
    { id: 's2', name: 'model_v1' }
];

const labelsOf = (groups: ReturnType<typeof getTileFieldOptions>) =>
    groups.map((group) => [group.label, group.options.map((option) => option.label)]);

describe('getTileFieldOptions', () => {
    it('groups tags, annotations and metadata, each led by its "all" row', () => {
        const groups = getTileFieldOptions({ tags, sources, metadataKeys: ['location'] });

        expect(labelsOf(groups)).toEqual([
            ['Tags', ['All tags', 'train', 'night_review']],
            ['Annotations', ['Classes', 'ground_truth', 'model_v1']],
            ['Metadata', ['location']]
        ]);
        expect(groups.map((group) => group.kind)).toEqual(['tag', 'class', 'metadata']);
        expect(groups[0].options[0]).toEqual({ id: 'tags', label: 'All tags' });
        expect(groups[1].options[0]).toEqual({ id: 'classes', label: 'Classes' });
        expect(groups[0].options[1].id).toBe('tag:t1');
        expect(groups[1].options[2].id).toBe('source:s2');
        expect(groups[2].options[0].id).toBe('metadata:location');
    });

    it('drops the Metadata group when there are no keys but keeps the "all" rows', () => {
        const groups = getTileFieldOptions({ tags: [], sources: [], metadataKeys: [] });

        expect(labelsOf(groups)).toEqual([
            ['Tags', ['All tags']],
            ['Annotations', ['Classes']]
        ]);
    });
});

describe('getShownTileFields', () => {
    it('keeps the stored fields that still exist, in option order', () => {
        const groups = getTileFieldOptions({ tags, sources, metadataKeys: ['location'] });

        expect(getShownTileFields(['tag:gone', 'tag:t1'], groups)).toEqual(['tag:t1']);
        expect(getShownTileFields(['metadata:location', 'classes'], groups)).toEqual([
            'classes',
            'metadata:location'
        ]);
    });
});

describe('filterTileFieldGroups', () => {
    const groups = getTileFieldOptions({ tags, sources, metadataKeys: ['night', 'location'] });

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

describe('getShowingGroup', () => {
    const groups = getTileFieldOptions({ tags, sources, metadataKeys: ['location'] });

    it('returns the options of the ids in the given order', () => {
        const options = getShowingGroup(['metadata:location', 'tag:t1'], groups);

        expect(options.map((option) => option.label)).toEqual(['location', 'train']);
    });

    it('skips ids that have no option', () => {
        expect(getShowingGroup(['tag:gone', 'classes'], groups).map((o) => o.id)).toEqual([
            'classes'
        ]);
    });
});

describe('getAnnotationTileFieldOptions', () => {
    it('offers the class name in one Annotation group', () => {
        const groups = getAnnotationTileFieldOptions();

        expect(groups).toEqual([
            {
                label: 'Annotation',
                kind: 'class',
                options: [{ id: 'classes', label: 'Class name' }]
            }
        ]);
    });
});
