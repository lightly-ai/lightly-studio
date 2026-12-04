import { describe, expect, it } from 'vitest';
import type { AnnotationView, ImageView } from '$lib/api/lightly_studio_local';
import { getAnnotationTileChips, getImageTileChips as buildImageTileChips } from './getTileChips';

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
    metadata_dict: { data: { camera: 'cam_03' } }
} as unknown as Pick<ImageView, 'annotations' | 'tags' | 'metadata_dict'>;

const sourceNames = { gt: 'Ground truth', pred: 'Predictions' };

const getImageTileChips = ({
    fields,
    sample: tileSample = sample,
    isSourceVisible = () => true,
    multipleSourcesVisible = false,
    customColors = {},
    customSourceColors = {}
}: {
    fields: string[];
    sample?: typeof sample;
    isSourceVisible?: (sourceId: string) => boolean;
    multipleSourcesVisible?: boolean;
    customColors?: Record<string, { color: string }>;
    customSourceColors?: Record<string, { color: string }>;
}) =>
    buildImageTileChips({
        fields,
        sample: tileSample,
        isSourceVisible,
        sourceNames,
        multipleSourcesVisible,
        enforceColoringByClass: false,
        customColors,
        customSourceColors
    });

describe('getImageTileChips', () => {
    it('gives one chip per tag for the tags field', () => {
        const chips = getImageTileChips({ fields: ['tags'], sample });
        expect(chips.map((chip) => chip.text)).toEqual(['checked', 'fixed']);
        expect(chips.every((chip) => chip.kind === 'tag')).toBe(true);
    });

    it('gives a chip for a single tag the image has', () => {
        const chips = getImageTileChips({ fields: ['tag:t3'], sample });
        expect(chips.map((chip) => chip.text)).toEqual(['fixed']);
    });

    it('gives one chip for a tag ticked as all tags and as a single tag', () => {
        const chips = getImageTileChips({ fields: ['tags', 'tag:t1'], sample });
        expect(chips.map((chip) => chip.id)).toEqual(['tag:t1', 'tag:t3']);
    });

    it('gives nothing for a tag the image lacks', () => {
        expect(getImageTileChips({ fields: ['tag:t2'], sample })).toEqual([]);
    });

    it('gives the metadata key as label and the value as text', () => {
        const [chip] = getImageTileChips({ fields: ['metadata:camera'], sample });
        expect(chip).toMatchObject({ kind: 'metadata', label: 'camera', text: 'cam_03' });
    });

    it('gives nothing for missing metadata', () => {
        expect(getImageTileChips({ fields: ['metadata:other'], sample })).toEqual([]);
    });

    it('gives nothing for an unknown field id', () => {
        expect(getImageTileChips({ fields: ['bogus'], sample })).toEqual([]);
    });

    it('gives one chip per class, with a count when the class is repeated', () => {
        const chips = getImageTileChips({ fields: ['classes'] });
        expect(chips.map((chip) => chip.text)).toEqual(['deer ×2', 'car ×2']);
        expect(chips.every((chip) => chip.kind === 'class' && chip.color)).toBe(true);
    });

    it('shows a class seen once without a count', () => {
        const single = { ...sample, annotations: [annotation('car', 'gt')] } as typeof sample;
        const [chip] = getImageTileChips({ fields: ['classes'], sample: single });
        expect(chip).toMatchObject({ id: 'class:car', text: 'car' });
    });

    it('skips classification annotations', () => {
        const onlyClassification = {
            ...sample,
            annotations: [annotation('cat', 'gt', 'classification')]
        } as typeof sample;
        expect(getImageTileChips({ fields: ['classes'], sample: onlyClassification })).toEqual([]);
    });

    it('gives the classification pills as class chips, by source while several are visible', () => {
        const [byClass] = getImageTileChips({ fields: ['classifications'] });
        expect(byClass).toMatchObject({ kind: 'class', text: 'cat', title: 'cat' });

        const customSourceColors = { 'Ground truth': { color: '#445566' } };
        const [bySource] = getImageTileChips({
            fields: ['classifications'],
            multipleSourcesVisible: true,
            customSourceColors
        });
        expect(bySource).toMatchObject({
            title: 'Ground truth: cat',
            color: 'rgba(68, 85, 102, 1)'
        });
    });

    it('counts classes of visible sources only, but keeps a hidden source for its own field', () => {
        const isSourceVisible = (sourceId: string) => sourceId !== 'gt';
        const classes = getImageTileChips({ fields: ['classes'], isSourceVisible });
        expect(classes.map((chip) => chip.text)).toEqual(['car']);
        const source = getImageTileChips({ fields: ['source:gt'], isSourceVisible });
        expect(source.map((chip) => chip.text)).toEqual(['deer ×2', 'car']);
    });

    it('gives one chip per class of a source, labelled with the source name', () => {
        const chips = getImageTileChips({ fields: ['source:gt'] });
        expect(chips.map((chip) => [chip.id, chip.label, chip.text])).toEqual([
            ['source:gt:deer', 'Ground truth', 'deer ×2'],
            ['source:gt:car', 'Ground truth', 'car']
        ]);
        expect(chips.every((chip) => chip.kind === 'source' && chip.color)).toBe(true);
    });

    it('gives nothing for a source the image has no annotations from', () => {
        expect(getImageTileChips({ fields: ['source:other'] })).toEqual([]);
    });

    it('stacks classes, sources, tags, then metadata', () => {
        const chips = getImageTileChips({
            fields: ['metadata:camera', 'tag:t1', 'source:pred', 'classes']
        });
        expect(chips.map((chip) => chip.kind)).toEqual([
            'class',
            'class',
            'source',
            'tag',
            'metadata'
        ]);
    });

    it('uses the custom color of a class and of a source', () => {
        const customColors = { deer: { color: '#112233' }, 'Ground truth': { color: '#778899' } };
        const customSourceColors = { 'Ground truth': { color: '#445566' } };
        const [deer] = getImageTileChips({ fields: ['classes'], customColors });
        const [gt] = getImageTileChips({
            fields: ['source:gt'],
            customColors,
            customSourceColors
        });
        expect(deer).toMatchObject({
            color: 'rgba(17, 34, 51, 1)',
            textColor: 'rgba(238, 221, 204, 1)'
        });
        expect(gt.color).toBe('rgba(68, 85, 102, 1)');
    });
});

describe('getAnnotationTileChips', () => {
    const deerBox = annotation('deer', 'gt') as unknown as AnnotationView;
    const chipsFor = (fields: string[], customColors = {}) =>
        getAnnotationTileChips({ fields, annotation: deerBox, customColors });

    it('gives the class name for the classes field', () => {
        const chips = chipsFor(['classes']);
        expect(chips.map((chip) => [chip.kind, chip.text])).toEqual([['class', 'deer']]);
        expect(chips[0].title).toBe('Class: deer');
    });

    it('gives no chips without fields', () => {
        expect(chipsFor([])).toEqual([]);
    });

    it('skips fields an annotation tile does not know', () => {
        expect(chipsFor(['metadata:camera', 'source:gt'])).toEqual([]);
    });

    it('follows the custom label colors', () => {
        const [chip] = chipsFor(['classes'], { deer: { color: '#123456' } });
        expect(chip.color).toBe('rgba(18, 52, 86, 1)');
    });
});
