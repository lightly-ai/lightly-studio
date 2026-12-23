import { beforeEach, describe, expect, it } from 'vitest';
import { get } from 'svelte/store';
import type { TileFieldId } from '#lib/utils/index.ts';
import { useTileFields } from './useTileFields';

const DEFAULTS: TileFieldId[] = ['classifications'];

describe('useTileFields', () => {
    beforeEach(() => {
        useTileFields().tileFields.set({});
    });

    it('stores the ticked fields per collection in localStorage', () => {
        useTileFields().toggleTileField('c1', 'tags', []);

        expect(JSON.parse(localStorage.getItem('lightlyStudio_tile_fields') ?? '')).toEqual({
            c1: ['tags']
        });
    });

    it('toggles a field on and off, starting from the default fields of the grid', () => {
        const { tileFields, toggleTileField } = useTileFields();

        toggleTileField('c1', 'tag:t1', DEFAULTS);
        expect(get(tileFields)).toEqual({ c1: ['classifications', 'tag:t1'] });

        toggleTileField('c1', 'classifications', DEFAULTS);
        expect(get(tileFields)).toEqual({ c1: ['tag:t1'] });
    });

    it('keeps the fields of each collection separate, each from its own defaults', () => {
        const { tileFields, toggleTileField } = useTileFields();

        toggleTileField('c1', 'tags', DEFAULTS);
        toggleTileField('c2', 'classes', []);

        expect(get(tileFields)).toEqual({ c1: ['classifications', 'tags'], c2: ['classes'] });
    });

    it('shows the default fields of a collection again after a reset', () => {
        const { tileFields, shownTileFields, resetTileFields } = useTileFields();
        tileFields.set({ c1: ['tags'], c2: ['classes'] });

        resetTileFields('c1');

        expect(get(shownTileFields)('c1', DEFAULTS)).toEqual(['classifications']);
        expect(get(tileFields)).toEqual({ c2: ['classes'] });
    });

    it('shows the default fields until the user picks some, and none for a stored empty list', () => {
        const { tileFields, shownTileFields } = useTileFields();
        tileFields.set({ c1: ['tags'], c2: [] });

        expect(get(shownTileFields)('c1', DEFAULTS)).toEqual(['tags']);
        expect(get(shownTileFields)('c2', DEFAULTS)).toEqual([]);
        expect(get(shownTileFields)('c3', DEFAULTS)).toEqual(['classifications']);
    });

    it('shows the default fields for a corrupted stored value', () => {
        const { tileFields, shownTileFields } = useTileFields();
        const corrupted = [null, 'text', { c1: 'tags' }] as unknown as Record<string, string[]>[];

        for (const stored of corrupted) {
            tileFields.set(stored);
            expect(get(shownTileFields)('c1', DEFAULTS)).toEqual(['classifications']);
        }
    });

    it('drops stored ids that are not tile fields', () => {
        const { tileFields, shownTileFields } = useTileFields();
        tileFields.set({ c1: ['tags', 'bogus', 'tag:t1', 'label:x'] });

        expect(get(shownTileFields)('c1', DEFAULTS)).toEqual(['tags', 'tag:t1']);
    });
});
