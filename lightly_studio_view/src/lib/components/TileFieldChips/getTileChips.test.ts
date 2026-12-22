import { describe, expect, it } from 'vitest';
import { getDefaultColor, type TileFieldId } from '#lib/utils/index.ts';
import { getAnnotationTileChips, getImageTileChips } from './getTileChips';

type GetImageTileChipsParams = Parameters<typeof getImageTileChips>[0];

const annotation = (label: string, sourceId: string, type = 'object_detection') => ({
    annotation_type: type,
    annotation_collection_id: sourceId,
    annotation_label: { annotation_label_name: label }
});

const sample = {
    annotations: [
        annotation('deer', 'gt'),
        annotation('deer', 'gt'),
        annotation('car', 'gt'),
        annotation('car', 'pred'),
        annotation('cat', 'gt', 'classification')
    ],
    tags: [
        { tag_id: 't1', name: 'checked' },
        { tag_id: 't3', name: 'fixed' }
    ],
    metadata_dict: { data: { camera: 'cam_03', lens: null, count: 0, night: false, gain: 1.23456 } }
} as unknown as GetImageTileChipsParams['sample'];

const defaultParams: GetImageTileChipsParams = {
    fields: [],
    sample,
    isSourceVisible: () => true,
    collectionIdToName: { gt: 'Ground truth', pred: 'Predictions' },
    customColors: {},
    customSourceColors: {}
};

describe('getImageTileChips', () => {
    it('gives one tag chip per tag for the tags field, in the default tag color', () => {
        const chips = getImageTileChips({ ...defaultParams, fields: ['tags'] });
        expect(chips.map((chip) => [chip.kind, chip.text])).toEqual([
            ['tag', 'checked'],
            ['tag', 'fixed']
        ]);
        expect(chips[0].color).toBe(getDefaultColor('checked', 1).color);
    });

    it('gives a chip for a single tag the image has, and nothing for one it lacks', () => {
        const chips = getImageTileChips({ ...defaultParams, fields: ['tag:t3', 'tag:t2'] });
        expect(chips.map((chip) => chip.text)).toEqual(['fixed']);
    });

    it('gives one chip for a tag ticked as all tags and as a single tag', () => {
        const chips = getImageTileChips({ ...defaultParams, fields: ['tags', 'tag:t1'] });
        expect(chips.map((chip) => chip.id)).toEqual(['tag:t1', 'tag:t3']);
    });

    it('gives the metadata key as label and the value as text', () => {
        const [chip] = getImageTileChips({ ...defaultParams, fields: ['metadata:camera'] });
        expect(chip).toMatchObject({ kind: 'metadata', label: 'camera', text: 'cam_03' });
    });

    it('formats zero, false and floats like the metadata filters do', () => {
        const chips = getImageTileChips({
            ...defaultParams,
            fields: ['metadata:count', 'metadata:night', 'metadata:gain']
        });
        expect(chips.map((chip) => chip.text)).toEqual(['0', 'false', '1.235']);
    });

    it('gives nothing for missing or null metadata', () => {
        const fields: TileFieldId[] = ['metadata:other', 'metadata:lens', 'metadata:constructor'];
        expect(getImageTileChips({ ...defaultParams, fields })).toEqual([]);
    });

    it('gives nothing for the filename, which is a bar of its own', () => {
        expect(getImageTileChips({ ...defaultParams, fields: ['filename'] })).toEqual([]);
    });

    it('gives one chip per class, with a count when repeated, by name when counts tie', () => {
        const chips = getImageTileChips({ ...defaultParams, fields: ['classes'] });
        expect(chips.map((chip) => chip.text)).toEqual(['car ×2', 'deer ×2']);
        expect(chips.every((chip) => chip.kind === 'class' && chip.color)).toBe(true);
    });

    it('fills a class chip with its custom label color, with text that reads on it', () => {
        const customColors = {
            deer: { color: '#123456', alpha: 1 },
            car: { color: '#ffdc00', alpha: 1 }
        };
        const chips = getImageTileChips({ ...defaultParams, fields: ['classes'], customColors });
        expect(chips.map(({ text, color, textColor }) => [text, color, textColor])).toEqual([
            ['car ×2', 'rgba(255, 220, 0, 1)', 'black'],
            ['deer ×2', 'rgba(18, 52, 86, 1)', 'white']
        ]);
    });

    it('fills a class chip opaque, also when its custom label color is translucent', () => {
        const customColors = { deer: { color: '#123456', alpha: 0.2 } };
        const deerChip = getImageTileChips({
            ...defaultParams,
            fields: ['classes'],
            customColors
        }).find((chip) => chip.text === 'deer ×2');
        expect(deerChip?.color).toBe('rgba(18, 52, 86, 1)');
    });

    it('skips classification annotations', () => {
        const onlyClassification = {
            ...sample,
            annotations: [annotation('cat', 'gt', 'classification')]
        } as unknown as GetImageTileChipsParams['sample'];
        const chips = getImageTileChips({
            ...defaultParams,
            fields: ['classes'],
            sample: onlyClassification
        });
        expect(chips).toEqual([]);
    });

    it('gives one class chip per classification class, colored by class for every source', () => {
        const twoSources = {
            annotations: [
                annotation('cat', 'gt', 'classification'),
                annotation('cat', 'pred', 'classification')
            ]
        } as unknown as GetImageTileChipsParams['sample'];
        const chips = getImageTileChips({
            ...defaultParams,
            fields: ['classifications'],
            sample: twoSources,
            customColors: { cat: { color: '#123456', alpha: 1 } },
            customSourceColors: { 'Ground truth': { color: '#445566', alpha: 1 } }
        });
        expect(chips).toEqual([
            {
                id: 'classification:cat',
                kind: 'class',
                text: 'cat',
                group: 'Classifications',
                color: 'rgba(18, 52, 86, 1)',
                textColor: 'white'
            }
        ]);
    });

    it('counts classes of visible sources only, but keeps a hidden source for its own field', () => {
        const isSourceVisible = (sourceId: string) => sourceId !== 'gt';
        const classes = getImageTileChips({
            ...defaultParams,
            fields: ['classes'],
            isSourceVisible
        });
        expect(classes.map((chip) => chip.text)).toEqual(['car']);
        const source = getImageTileChips({
            ...defaultParams,
            fields: ['source:gt'],
            isSourceVisible
        });
        expect(source.map((chip) => chip.text)).toEqual(['deer ×2', 'car', 'cat']);
    });

    it('gives one chip per class of a source, classifications included, labelled with the source name', () => {
        const chips = getImageTileChips({ ...defaultParams, fields: ['source:gt'] });
        expect(chips.map((chip) => [chip.id, chip.label, chip.text])).toEqual([
            ['source:gt:deer', 'Ground truth', 'deer ×2'],
            ['source:gt:car', 'Ground truth', 'car'],
            ['source:gt:cat', 'Ground truth', 'cat']
        ]);
        expect(chips.every((chip) => chip.kind === 'source' && chip.color)).toBe(true);
    });

    it('names a source without a known name like the classification pills do', () => {
        const [chip] = getImageTileChips({
            ...defaultParams,
            fields: ['source:gt'],
            collectionIdToName: {}
        });
        expect(chip.label).toBe('Collection gt');
    });

    it('gives nothing for a source the image has no annotations from', () => {
        expect(getImageTileChips({ ...defaultParams, fields: ['source:other'] })).toEqual([]);
    });

    it('stacks tags, classifications, classes, sources, then metadata', () => {
        const chips = getImageTileChips({
            ...defaultParams,
            fields: ['metadata:camera', 'source:pred', 'classes', 'classifications', 'tag:t1']
        });
        expect(chips.map((chip) => chip.id)).toEqual([
            'tag:t1',
            'classification:cat',
            'class:deer',
            'class:car',
            'source:pred:car',
            'metadata:camera'
        ]);
    });

    it('puts the class with the most annotations first, for classes and for sources', () => {
        const fewDeerManyCars = {
            annotations: [
                annotation('deer', 'gt'),
                annotation('car', 'gt'),
                annotation('car', 'gt')
            ]
        } as unknown as GetImageTileChipsParams['sample'];
        const params = { ...defaultParams, sample: fewDeerManyCars };
        const classes = getImageTileChips({ ...params, fields: ['classes'] });
        const source = getImageTileChips({ ...params, fields: ['source:gt'] });
        expect(classes.map((chip) => chip.text)).toEqual(['car ×2', 'deer']);
        expect(source.map((chip) => chip.text)).toEqual(['car ×2', 'deer']);
    });

    it('shows a class of a ticked source once, as the source chip with its count', () => {
        const chips = getImageTileChips({
            ...defaultParams,
            fields: ['classes', 'classifications', 'source:gt']
        });
        expect(chips.map((chip) => [chip.kind, chip.text])).toEqual([
            ['class', 'car'],
            ['source', 'deer ×2'],
            ['source', 'car'],
            ['source', 'cat']
        ]);
    });

    it('names the tooltip line of each chip: its kind, source name or metadata key', () => {
        const chips = getImageTileChips({
            ...defaultParams,
            fields: ['tags', 'classifications', 'classes', 'source:pred', 'metadata:camera']
        });
        expect(chips.map((chip) => [chip.text, chip.group])).toEqual([
            ['checked', 'Tags'],
            ['fixed', 'Tags'],
            ['cat', 'Classifications'],
            ['deer ×2', 'Classes'],
            ['car', 'Classes'],
            ['car', 'Predictions'],
            ['cam_03', 'camera']
        ]);
    });
});

describe('getAnnotationTileChips', () => {
    const chipsFor = (fields: TileFieldId[], customColors = {}) =>
        getAnnotationTileChips({ fields, className: 'deer', customColors });

    it('gives the class name for the classes field, in its custom label color', () => {
        const chips = chipsFor(['classes'], { deer: { color: '#123456', alpha: 1 } });
        expect(chips).toEqual([
            {
                id: 'class:deer',
                kind: 'class',
                text: 'deer',
                group: 'Classes',
                color: 'rgba(18, 52, 86, 1)',
                textColor: 'white'
            }
        ]);
    });

    it('skips fields an annotation tile does not know', () => {
        expect(chipsFor(['metadata:camera', 'source:gt'])).toEqual([]);
    });
});
