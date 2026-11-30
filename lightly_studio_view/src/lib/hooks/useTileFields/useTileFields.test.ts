import { beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import {
    getCollectionTileFields,
    getTileFieldKind,
    metadataTileField,
    sourceTileField,
    tagTileField,
    useTileFields
} from './useTileFields';

describe('useTileFields', () => {
    beforeEach(() => {
        const { tileFields } = useTileFields();
        tileFields.set({});
    });

    it('toggles a field on and off', () => {
        const { tileFields, toggleTileField } = useTileFields();

        toggleTileField('c1', 'tag:t1');
        expect(get(tileFields)).toEqual({ c1: ['tag:t1'] });

        toggleTileField('c1', 'tag:t1');
        expect(get(tileFields)).toEqual({ c1: [] });
    });

    it('keeps the fields of each collection separate', () => {
        const { tileFields, toggleTileField, clearTileFields } = useTileFields();

        toggleTileField('c1', 'tags');
        toggleTileField('c2', 'classes');
        clearTileFields('c1');

        expect(get(tileFields)).toEqual({ c1: [], c2: ['classes'] });
    });

    it('stores the fields in localStorage', () => {
        const { toggleTileField } = useTileFields();

        toggleTileField('c1', 'tags');

        expect(JSON.parse(localStorage.getItem('tileFields') ?? '')).toEqual({ c1: ['tags'] });
    });
});

describe('getTileFieldKind', () => {
    it.each([
        ['classes', 'class'],
        ['tags', 'tag'],
        ['tag:x', 'tag'],
        ['source:x', 'source'],
        ['metadata:k', 'metadata']
    ])('maps %s to %s', (fieldId, kind) => {
        expect(getTileFieldKind(fieldId)).toBe(kind);
    });

    it('maps the field id builders back to their kind', () => {
        expect(getTileFieldKind(tagTileField('t'))).toBe('tag');
        expect(getTileFieldKind(sourceTileField('s'))).toBe('source');
        expect(getTileFieldKind(metadataTileField('m'))).toBe('metadata');
    });
});

describe('getCollectionTileFields', () => {
    it('returns no fields for a collection without a choice', () => {
        expect(getCollectionTileFields({}, 'c1')).toEqual([]);
    });
});

describe('useTileFieldsEnabled', () => {
    beforeEach(() => {
        vi.resetModules();
    });

    const loadEnabled = async (flags: string[]) => {
        // Load both modules fresh, so the module-level store makes its request again.
        const sdkModule = await import('$lib/api/lightly_studio_local/sdk.gen');
        vi.spyOn(sdkModule, 'getFeatures').mockResolvedValue({
            data: flags,
            request: new Request('http://localhost'),
            response: new Response()
        });
        const module = await import('./useTileFields');
        const enabled = module.useTileFieldsEnabled();
        await new Promise((resolve) => setTimeout(resolve, 0));
        return get(enabled);
    };

    it('is true when the backend lists tile_fields', async () => {
        expect(await loadEnabled(['tile_fields'])).toBe(true);
    });

    it('is false when the backend does not', async () => {
        expect(await loadEnabled([])).toBe(false);
    });
});
