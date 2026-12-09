import { describe, expect, it } from 'vitest';
import {
    isTileFieldId,
    metadataTileField,
    parseTileField,
    sourceTileField,
    tagTileField
} from './tileFieldIds';

describe('tileFieldIds', () => {
    it('builds the field id of a tag, a source and a metadata key', () => {
        expect([tagTileField('t1'), sourceTileField('s1'), metadataTileField('a:b')]).toEqual([
            'tag:t1',
            'source:s1',
            'metadata:a:b'
        ]);
    });

    it('splits a field id at its first colon', () => {
        expect(parseTileField('metadata:a:b')).toEqual({ prefix: 'metadata', key: 'a:b' });
        expect(parseTileField('tags')).toEqual({ prefix: 'tags', key: '' });
    });

    it('tells a known field id from another value', () => {
        expect(['tags', 'filename', 'tag:t1', 'metadata:a:b'].every(isTileFieldId)).toBe(true);
        expect(['bogus', 'tag', 'tag:', 'metadata:', 'label:x', 7, null].some(isTileFieldId)).toBe(
            false
        );
    });
});
