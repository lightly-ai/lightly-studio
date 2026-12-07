import { describe, expect, it } from 'vitest';
import { getImageTileChips } from './getTileChips';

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
    ]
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
    it('gives nothing for the filename, which is a bar of its own', () => {
        expect(getImageTileChips({ ...defaultParams, fields: ['filename'] })).toEqual([]);
    });

    it('gives one chip per class, with a count when the class is repeated', () => {
        const chips = getImageTileChips({ ...defaultParams, fields: ['classes'] });
        expect(chips.map((chip) => chip.text)).toEqual(['deer ×2', 'car ×2']);
        expect(chips.every((chip) => chip.kind === 'class' && chip.color)).toBe(true);
    });

    it('fills a class chip with its custom label color, with text that reads on it', () => {
        const customColors = {
            deer: { color: '#123456', alpha: 1 },
            car: { color: '#ffdc00', alpha: 1 }
        };
        const chips = getImageTileChips({ ...defaultParams, fields: ['classes'], customColors });
        expect(chips.map(({ color, textColor }) => [color, textColor])).toEqual([
            ['rgba(18, 52, 86, 1)', 'white'],
            ['rgba(255, 220, 0, 1)', 'black']
        ]);
    });

    it('fills a class chip opaque, also when its custom label color is translucent', () => {
        const customColors = { deer: { color: '#123456', alpha: 0.2 } };
        const [deerChip] = getImageTileChips({
            ...defaultParams,
            fields: ['classes'],
            customColors
        });
        expect(deerChip.color).toBe('rgba(18, 52, 86, 1)');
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
                title: 'cat',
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

    it('stacks classifications, classes, then sources', () => {
        const chips = getImageTileChips({
            ...defaultParams,
            fields: ['source:pred', 'classes', 'classifications']
        });
        expect(chips.map((chip) => chip.id)).toEqual([
            'classification:cat',
            'class:deer',
            'class:car',
            'source:pred:car'
        ]);
    });
});
