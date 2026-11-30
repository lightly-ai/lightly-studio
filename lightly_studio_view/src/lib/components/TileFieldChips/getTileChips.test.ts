import { describe, expect, it } from 'vitest';
import type { ImageView } from '$lib/api/lightly_studio_local';
import { getImageTileChips } from './getTileChips';

const sample = {
    tags: [
        { tag_id: 't1', name: 'checked' },
        { tag_id: 't3', name: 'fixed' }
    ],
    metadata_dict: { data: { camera: 'cam_03' } }
} as unknown as Pick<ImageView, 'tags' | 'metadata_dict'>;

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
        expect(chips.map((chip) => chip.text)).toEqual(['checked', 'fixed']);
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

    it('puts tag chips before metadata chips', () => {
        const chips = getImageTileChips({ fields: ['metadata:camera', 'tag:t1'], sample });
        expect(chips.map((chip) => chip.kind)).toEqual(['tag', 'metadata']);
    });

    it('gives nothing for an unknown field id', () => {
        expect(getImageTileChips({ fields: ['bogus'], sample })).toEqual([]);
    });
});
