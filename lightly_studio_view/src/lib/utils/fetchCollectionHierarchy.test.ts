import { describe, it, expect, vi, beforeEach } from 'vitest';
import type { CollectionView } from '#lib/api/lightly_studio_local/index.ts';
import { fetchCollectionHierarchy } from '#lib/utils/index.ts';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    readCollectionHierarchy: vi.fn()
}));

const { readCollectionHierarchy } = await import('#lib/api/lightly_studio_local/sdk.gen.ts');

describe('fetchCollectionHierarchy', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('should fetch hierarchy successfully', async () => {
        const mockHierarchy: CollectionView[] = [
            {
                collection_id: 'dataset-id',
                name: 'Dataset',
                parent_collection_id: null,
                sample_type: 'IMAGE'
            } as unknown as CollectionView,
            {
                collection_id: 'collection-id',
                name: 'Collection',
                parent_collection_id: 'dataset-id',
                sample_type: 'IMAGE'
            } as unknown as CollectionView
        ];

        vi.mocked(readCollectionHierarchy).mockResolvedValue({
            data: mockHierarchy,
            error: undefined,
            request: {} as Request,
            response: {} as Response
        });

        const result = await fetchCollectionHierarchy('dataset-id');

        expect(result).toEqual(mockHierarchy);
        expect(readCollectionHierarchy).toHaveBeenCalledWith({
            path: { collection_id: 'dataset-id' },
            throwOnError: true
        });
    });

    it('should keep the original error when the API call fails', async () => {
        const networkError = new TypeError('Failed to fetch');
        vi.mocked(readCollectionHierarchy).mockRejectedValue(networkError);

        await expect(fetchCollectionHierarchy('dataset-id')).rejects.toBe(networkError);
    });
});
