import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { CollectionViewWithCount } from '#lib/api/lightly_studio_local/index.ts';
import { fetchCollection } from '#lib/utils/index.ts';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    readCollection: vi.fn()
}));

const { readCollection } = await import('#lib/api/lightly_studio_local/sdk.gen.ts');

describe('fetchCollection', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('should fetch collection successfully', async () => {
        const mockCollection: CollectionViewWithCount = {
            collection_id: 'test-id',
            name: 'Test Collection',
            parent_collection_id: null,
            sample_type: 'IMAGE',
            num_samples: 10
        } as unknown as CollectionViewWithCount;

        vi.mocked(readCollection).mockResolvedValue({
            data: mockCollection,
            error: undefined,
            request: {} as Request,
            response: {} as Response
        });

        const result = await fetchCollection('test-id');

        expect(result).toEqual(mockCollection);
        expect(readCollection).toHaveBeenCalledWith({
            path: { collection_id: 'test-id' },
            throwOnError: true
        });
    });

    it('should keep the original error when the API call fails', async () => {
        const networkError = new TypeError('Failed to fetch');
        vi.mocked(readCollection).mockRejectedValue(networkError);

        await expect(fetchCollection('test-id')).rejects.toBe(networkError);
    });
});
