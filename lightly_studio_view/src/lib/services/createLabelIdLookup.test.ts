import { describe, expect, it, vi } from 'vitest';
import { createLabelIdLookup } from './createLabelIdLookup';

const setup = (
    createLabel: (className: string) => Promise<string>,
    getDatasetId: () => string = () => 'dataset-1'
) =>
    createLabelIdLookup({
        getLabels: async () => [{ annotation_label_name: 'cat', annotation_label_id: 'cat-id' }],
        createLabel,
        getDatasetId
    });

describe('createLabelIdLookup', () => {
    it('finds an existing class without creating it', async () => {
        const createLabel = vi.fn();

        await expect(setup(createLabel)('cat')).resolves.toBe('cat-id');
        expect(createLabel).not.toHaveBeenCalled();
    });

    it('creates a new class once for two boxes drawn during the creation', async () => {
        let finish: (id: string) => void = () => {};
        const createLabel = vi.fn(() => new Promise<string>((resolve) => (finish = resolve)));
        const getLabelId = setup(createLabel);

        const first = getLabelId('dog');
        const second = getLabelId('dog');
        await vi.waitFor(() => expect(createLabel).toHaveBeenCalled());
        finish('dog-id');

        await expect(first).resolves.toBe('dog-id');
        await expect(second).resolves.toBe('dog-id');
        expect(createLabel).toHaveBeenCalledOnce();
    });

    it('tries again after a failed creation', async () => {
        const createLabel = vi
            .fn()
            .mockRejectedValueOnce(new Error('offline'))
            .mockResolvedValueOnce('dog-id');
        const getLabelId = setup(createLabel);

        await expect(getLabelId('dog')).rejects.toThrow('offline');

        await expect(getLabelId('dog')).resolves.toBe('dog-id');
    });

    it('creates the class again in another dataset', async () => {
        const createLabel = vi
            .fn()
            .mockResolvedValueOnce('dog-id-of-dataset-1')
            .mockResolvedValueOnce('dog-id-of-dataset-2');
        let datasetId = 'dataset-1';
        const getLabelId = setup(createLabel, () => datasetId);

        await expect(getLabelId('dog')).resolves.toBe('dog-id-of-dataset-1');
        datasetId = 'dataset-2';

        await expect(getLabelId('dog')).resolves.toBe('dog-id-of-dataset-2');
    });

    it('creates the class again after the created class got another name', async () => {
        let labels = [{ annotation_label_name: 'cat', annotation_label_id: 'cat-id' }];
        const createLabel = vi
            .fn()
            .mockResolvedValueOnce('dog-id')
            .mockResolvedValueOnce('new-dog-id');
        const getLabelId = createLabelIdLookup({
            getLabels: async () => labels,
            createLabel,
            getDatasetId: () => 'dataset-1'
        });

        await expect(getLabelId('dog')).resolves.toBe('dog-id');
        labels = [{ annotation_label_name: 'wolf', annotation_label_id: 'dog-id' }];

        await expect(getLabelId('dog')).resolves.toBe('new-dog-id');
    });

    it('reuses a created class that the class list does not show yet', async () => {
        const createLabel = vi.fn().mockResolvedValueOnce('dog-id');
        const getLabelId = setup(createLabel);

        await expect(getLabelId('dog')).resolves.toBe('dog-id');

        await expect(getLabelId('dog')).resolves.toBe('dog-id');
        expect(createLabel).toHaveBeenCalledOnce();
    });
});
