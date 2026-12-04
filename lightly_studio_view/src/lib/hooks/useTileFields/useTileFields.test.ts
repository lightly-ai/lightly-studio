import { beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import { getCollectionTileFields, useTileFields } from './useTileFields';

describe('useTileFields', () => {
    beforeEach(() => {
        const { tileFields } = useTileFields();
        tileFields.set({});
    });

    it('toggles a field on and off, starting from the classification pills', () => {
        const { tileFields, toggleTileField } = useTileFields();

        toggleTileField('c1', 'tag:t1');
        expect(get(tileFields)).toEqual({ c1: ['classifications', 'tag:t1'] });

        toggleTileField('c1', 'classifications');
        expect(get(tileFields)).toEqual({ c1: ['tag:t1'] });
    });

    it('keeps the fields of each collection separate', () => {
        const { tileFields, toggleTileField, clearTileFields } = useTileFields();

        toggleTileField('c1', 'tags');
        toggleTileField('c2', 'classes');
        clearTileFields('c1');

        expect(get(tileFields)).toEqual({ c1: [], c2: ['classifications', 'classes'] });
    });

    it('stores the fields in localStorage', () => {
        const { toggleTileField } = useTileFields();

        toggleTileField('c1', 'tags');

        expect(JSON.parse(localStorage.getItem('tileFields') ?? '')).toEqual({
            c1: ['classifications', 'tags']
        });
    });
});

describe('getCollectionTileFields', () => {
    it('returns the classification pills for a collection without a choice', () => {
        expect(getCollectionTileFields({}, 'c1')).toEqual(['classifications']);
    });

    it('returns no fields for a collection the user cleared', () => {
        expect(getCollectionTileFields({ c1: [] }, 'c1')).toEqual([]);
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
