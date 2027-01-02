import { describe, expect, it } from 'vitest';
import { getDatasetName } from './datasetName';

describe('getDatasetName', () => {
    it('returns the name of the root collection', () => {
        const collections = [
            { collection_id: 'child', name: 'sequences' },
            { collection_id: 'root', name: 'my_dataset' }
        ];
        expect(getDatasetName(collections, 'root')).toBe('my_dataset');
    });

    it('returns undefined when the root collection is not loaded', () => {
        expect(getDatasetName([undefined], 'root')).toBeUndefined();
    });
});
