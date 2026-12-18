import {
    createSampling,
    computeSimilarityMetadata,
    computeTypicalityMetadata
} from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { get, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useCreateSampling } from './useCreateSampling';
import { ApiError } from '#lib/api/ApiError.ts';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    createSampling: vi.fn(),
    computeSimilarityMetadata: vi.fn(),
    computeTypicalityMetadata: vi.fn()
}));

vi.mock('svelte-sonner', () => ({
    toast: {
        error: vi.fn(),
        success: vi.fn()
    }
}));

const { toast } = await import('svelte-sonner');

describe('useCreateSampling', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('submit with diversity calls createSampling with correct args and resolves success', async () => {
        vi.mocked(createSampling).mockResolvedValue({ data: {}, error: null } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([
            {
                tag_id: 'tag-1',
                name: 'my-tag',
                created_at: new Date(),
                updated_at: new Date()
            }
        ]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'diversity',
            nSamplesToSelect: 5,
            samplingResultTagName: 'my-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(result).toBe(true);
        expect(createSampling).toHaveBeenCalledWith({
            path: { collection_id: 'col-1' },
            body: {
                n_samples_to_select: 5,
                sampling_result_tag_name: 'my-tag',
                strategies: [{ strategy_name: 'diversity', embedding_model_name: null }],
                metadata_computations: [],
                filter: undefined
            }
        });
        expect(loadTags).toHaveBeenCalled();
        expect(setTagSelected).toHaveBeenCalledWith('tag-1', true);
        expect(closeSamplingDialog).toHaveBeenCalled();
    });

    it('submit with typicality submits typicality computation with selection', async () => {
        vi.mocked(computeTypicalityMetadata).mockResolvedValue({ data: {}, error: null } as never);
        vi.mocked(createSampling).mockResolvedValue({ data: {}, error: null } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'typicality',
            nSamplesToSelect: 10,
            samplingResultTagName: 'result-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(result).toBe(true);
        expect(computeTypicalityMetadata).not.toHaveBeenCalled();
        expect(createSampling).toHaveBeenCalledWith({
            path: { collection_id: 'col-1' },
            body: {
                n_samples_to_select: 10,
                sampling_result_tag_name: 'result-tag',
                strategies: [{ strategy_name: 'weights', metadata_key: 'typicality' }],
                metadata_computations: [{ kind: 'typicality', metadata_name: 'typicality' }],
                filter: undefined
            }
        });
    });

    it('submit with similarity submits similarity computation with selection', async () => {
        vi.mocked(computeSimilarityMetadata).mockResolvedValue({ data: {}, error: null } as never);
        vi.mocked(createSampling).mockResolvedValue({ data: {}, error: null } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'similarity',
            nSamplesToSelect: 8,
            samplingResultTagName: 'sim-tag',
            queryTagId: 'query-tag-id',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(result).toBe(true);
        expect(computeSimilarityMetadata).not.toHaveBeenCalled();
        expect(createSampling).toHaveBeenCalledWith({
            path: { collection_id: 'col-1' },
            body: {
                n_samples_to_select: 8,
                sampling_result_tag_name: 'sim-tag',
                strategies: [{ strategy_name: 'weights', metadata_key: 'similarity' }],
                metadata_computations: [
                    {
                        kind: 'similarity',
                        metadata_name: 'similarity',
                        query_tag_id: 'query-tag-id'
                    }
                ],
                filter: undefined
            }
        });
    });

    it('submit with similarity when isSimilaritySupported is false toasts error and returns false without calling API', async () => {
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: false,
            samplingStrategy: 'similarity',
            nSamplesToSelect: 8,
            samplingResultTagName: 'sim-tag',
            queryTagId: 'query-tag-id',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(result).toBe(false);
        expect(toast.error).toHaveBeenCalledWith(
            'Similarity is only available for image collections.'
        );
        expect(computeSimilarityMetadata).not.toHaveBeenCalled();
        expect(createSampling).not.toHaveBeenCalled();
    });

    it('API error in createSampling toasts error and returns false', async () => {
        vi.mocked(createSampling).mockResolvedValue({
            data: null,
            error: new ApiError('sampling failed', 400)
        } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'diversity',
            nSamplesToSelect: 5,
            samplingResultTagName: 'my-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(result).toBe(false);
        expect(toast.error).toHaveBeenCalledWith('sampling failed');
        expect(closeSamplingDialog).not.toHaveBeenCalled();
    });

    it('isSubmitting is true during submit and false after', async () => {
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const hook = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });

        let submittingDuringCall = false;
        vi.mocked(createSampling).mockImplementation(async () => {
            submittingDuringCall = get(hook.isSubmitting);
            return { data: {}, error: null } as never;
        });

        expect(get(hook.isSubmitting)).toBe(false);

        await hook.submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'diversity',
            nSamplesToSelect: 5,
            samplingResultTagName: 'my-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(submittingDuringCall).toBe(true);
        expect(get(hook.isSubmitting)).toBe(false);
    });

    it('loadingMessage reflects the current step', async () => {
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const hook = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });

        const messages: string[] = [];
        vi.mocked(computeTypicalityMetadata).mockImplementation(async () => {
            messages.push(get(hook.loadingMessage));
            return { data: {}, error: null } as never;
        });
        vi.mocked(createSampling).mockImplementation(async () => {
            messages.push(get(hook.loadingMessage));
            return { data: {}, error: null } as never;
        });

        await hook.submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'typicality',
            nSamplesToSelect: 10,
            samplingResultTagName: 'result-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(messages).toEqual(['Creating sampling...']);
        expect(get(hook.loadingMessage)).toBe('');
    });

    it('submit with class_balancing and uniform mode calls createSampling with balance strategy', async () => {
        vi.mocked(createSampling).mockResolvedValue({ data: {}, error: null } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'class_balancing',
            nSamplesToSelect: 20,
            samplingResultTagName: 'balanced-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(result).toBe(true);
        expect(createSampling).toHaveBeenCalledWith({
            path: { collection_id: 'col-1' },
            body: {
                n_samples_to_select: 20,
                sampling_result_tag_name: 'balanced-tag',
                strategies: [{ strategy_name: 'balance', target_distribution: 'uniform' }],
                metadata_computations: [],
                filter: undefined
            }
        });
        expect(computeTypicalityMetadata).not.toHaveBeenCalled();
        expect(computeSimilarityMetadata).not.toHaveBeenCalled();
    });

    it('submit with class_balancing includes annotation source when provided', async () => {
        vi.mocked(createSampling).mockResolvedValue({ data: {}, error: null } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'class_balancing',
            nSamplesToSelect: 20,
            samplingResultTagName: 'balanced-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            annotationSourceId: 'annotation-source-2',
            samplingFilter: null
        });

        expect(result).toBe(true);
        expect(createSampling).toHaveBeenCalledWith({
            path: { collection_id: 'col-1' },
            body: {
                n_samples_to_select: 20,
                sampling_result_tag_name: 'balanced-tag',
                strategies: [
                    {
                        strategy_name: 'balance',
                        target_distribution: 'uniform',
                        annotation_source_id: 'annotation-source-2'
                    }
                ],
                metadata_computations: [],
                filter: undefined
            }
        });
    });

    it('submit with class_balancing and input mode passes input as target_distribution', async () => {
        vi.mocked(createSampling).mockResolvedValue({ data: {}, error: null } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'class_balancing',
            nSamplesToSelect: 15,
            samplingResultTagName: 'balanced-tag',
            queryTagId: '',
            balancingMode: 'input',
            samplingFilter: null
        });

        expect(result).toBe(true);
        expect(createSampling).toHaveBeenCalledWith({
            path: { collection_id: 'col-1' },
            body: {
                n_samples_to_select: 15,
                sampling_result_tag_name: 'balanced-tag',
                strategies: [{ strategy_name: 'balance', target_distribution: 'input' }],
                metadata_computations: [],
                filter: undefined
            }
        });
    });

    it('API error in createSampling for class_balancing toasts error and returns false', async () => {
        vi.mocked(createSampling).mockResolvedValue({
            data: null,
            error: new ApiError('balance failed', 400)
        } as never);
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSamplingDialog = vi.fn();
        const tagsStore = writable([]);

        const { submit } = useCreateSampling({
            tags: tagsStore,
            setTagSelected,
            loadTags,
            closeSamplingDialog
        });
        const result = await submit({
            collectionId: 'col-1',
            isSimilaritySupported: true,
            samplingStrategy: 'class_balancing',
            nSamplesToSelect: 20,
            samplingResultTagName: 'balanced-tag',
            queryTagId: '',
            balancingMode: 'uniform',
            samplingFilter: null
        });

        expect(result).toBe(false);
        expect(toast.error).toHaveBeenCalledWith('balance failed');
        expect(closeSamplingDialog).not.toHaveBeenCalled();
    });
});
