import { createSampling } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { get, writable } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useSubmitCombinationSelection } from './useSubmitCombinationSelection';
import { ApiError } from '#lib/api/ApiError.ts';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    createSampling: vi.fn()
}));

vi.mock('svelte-sonner', () => ({
    toast: { error: vi.fn(), success: vi.fn(), warning: vi.fn() }
}));

const mockTrackEvent = vi.fn();
vi.mock('#lib/hooks/index.ts', () => ({
    usePostHog: () => ({ trackEvent: mockTrackEvent })
}));

const { toast } = await import('svelte-sonner');

function samplingSuccess(nSamplesWithoutEmbedding = 0, nSamplesSelected = 10) {
    return {
        data: {
            n_samples_without_embedding: nSamplesWithoutEmbedding,
            n_samples_selected: nSamplesSelected
        },
        error: null
    } as never;
}

describe('useSubmitCombinationSelection', () => {
    const defaultHookParams = {
        tags: writable([]),
        setTagSelected: vi.fn(),
        loadTags: vi.fn().mockResolvedValue(undefined),
        closeSelectionDialog: vi.fn(),
        filteredSampleCount: writable(100)
    };

    const defaultSubmitParams = {
        collectionId: 'col-1',
        instances: [
            { id: 'inst-1', type: 'diversity' as const, params: { strength: 1 }, isExpanded: true }
        ],
        nSamplesToSelect: 10,
        selectionResultTagName: 'my-tag',
        selectionFilter: null
    };

    beforeEach(() => {
        vi.clearAllMocks();
        vi.mocked(createSampling).mockResolvedValue(samplingSuccess());
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    it.each(['image', 'video'] as const)(
        'submits separate source and example tags for %s',
        async (filter_type) => {
            const filter = { filter_type, sample_filter: { tag_ids: ['source-tag'] } };
            const { submit } = useSubmitCombinationSelection({ ...defaultHookParams });
            const call = submit({
                ...defaultSubmitParams,
                selectionFilter: filter,
                instances: [
                    { id: 'typ', type: 'typicality', params: { strength: 1 }, isExpanded: true },
                    {
                        id: 'sim',
                        type: 'similarity',
                        params: { strength: 2, query_tag_id: 'example-tag' },
                        isExpanded: true
                    }
                ]
            });
            expect(createSampling).toHaveBeenCalledTimes(1);
            expect(createSampling).toHaveBeenCalledWith(
                expect.objectContaining({
                    body: expect.objectContaining({
                        sampling_result_tag_name: 'my-tag',
                        filter,
                        metadata_computations: [
                            { kind: 'typicality', metadata_name: 'typicality-typ' },
                            {
                                kind: 'similarity',
                                metadata_name: 'similarity-sim',
                                query_tag_id: 'example-tag'
                            }
                        ],
                        strategies: [
                            {
                                strategy_name: 'weights',
                                metadata_key: 'typicality-typ',
                                strength: 1
                            },
                            {
                                strategy_name: 'weights',
                                metadata_key: 'similarity-sim',
                                strength: 2
                            }
                        ]
                    })
                })
            );
            expect(await call).toBe(true);
        }
    );

    it('calls createSampling with mapped strategies, count, tag name, and filter', async () => {
        const selectionFilter = {
            filter_type: 'image' as const,
            sample_filter: { tag_ids: ['tag-1'] }
        };

        const { submit } = useSubmitCombinationSelection({ ...defaultHookParams });
        await submit({
            ...defaultSubmitParams,
            nSamplesToSelect: 20,
            selectionResultTagName: 'result-tag',
            selectionFilter
        });

        expect(createSampling).toHaveBeenCalledWith({
            path: { collection_id: 'col-1' },
            body: {
                n_samples_to_select: 20,
                sampling_result_tag_name: 'result-tag',
                strategies: [
                    { strategy_name: 'diversity', embedding_model_name: null, strength: 1 }
                ],
                metadata_computations: [],
                filter: selectionFilter
            }
        });
    });

    it('passes the preselected tag to createSampling', async () => {
        const { submit } = useSubmitCombinationSelection({ ...defaultHookParams });
        await submit({ ...defaultSubmitParams, preselectedTagId: 'preselected-tag' });

        expect(createSampling).toHaveBeenCalledWith(
            expect.objectContaining({
                body: expect.objectContaining({ preselected_tag_id: 'preselected-tag' })
            })
        );
    });

    it('returns false and toasts error when createSampling fails', async () => {
        vi.mocked(createSampling).mockResolvedValue({
            data: undefined,
            error: new ApiError('Server error', 500)
        } as never);
        const loadTags = vi.fn();
        const closeSelectionDialog = vi.fn();

        const { submit } = useSubmitCombinationSelection({
            ...defaultHookParams,
            loadTags,
            closeSelectionDialog
        });
        const result = await submit({ ...defaultSubmitParams, selectionResultTagName: 'fail-tag' });

        expect(result).toBe(false);
        expect(toast.error).toHaveBeenCalledWith('Server error');
        expect(loadTags).not.toHaveBeenCalled();
        expect(closeSelectionDialog).not.toHaveBeenCalled();
    });

    it('reports an unexpected error and allows another submit', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {});
        vi.mocked(createSampling).mockRejectedValueOnce(new Error('Network down'));
        const closeSelectionDialog = vi.fn();
        const { isSubmitting, submit } = useSubmitCombinationSelection({
            ...defaultHookParams,
            closeSelectionDialog
        });

        expect(await submit(defaultSubmitParams)).toBe(false);

        expect(toast.error).toHaveBeenCalledWith('Failed to create selection: Network down');
        expect(mockTrackEvent).toHaveBeenCalledWith(
            'sampling_triggered',
            expect.objectContaining({ success: false, error_message: 'Network down' })
        );
        expect(closeSelectionDialog).not.toHaveBeenCalled();
        expect(get(isSubmitting)).toBe(false);
        expect(await submit(defaultSubmitParams)).toBe(true);
    });

    it('still succeeds when the tags fail to reload', async () => {
        vi.spyOn(console, 'error').mockImplementation(() => {});
        const loadTags = vi.fn().mockRejectedValue(new Error('Tags failed'));
        const { submit } = useSubmitCombinationSelection({ ...defaultHookParams, loadTags });

        expect(await submit(defaultSubmitParams)).toBe(true);

        expect(loadTags).toHaveBeenCalledOnce();
        expect(toast.success).toHaveBeenCalledWith('Sampling created successfully');
        expect(toast.error).not.toHaveBeenCalled();
    });

    it('on success: reloads tags, selects matching new tag, closes dialog, shows toast', async () => {
        const loadTags = vi.fn().mockResolvedValue(undefined);
        const setTagSelected = vi.fn();
        const closeSelectionDialog = vi.fn();
        const tags = writable([
            {
                tag_id: 'tag-abc',
                name: 'new-tag',
                created_at: new Date(),
                updated_at: new Date()
            }
        ]);

        const { submit } = useSubmitCombinationSelection({
            ...defaultHookParams,
            tags,
            loadTags,
            setTagSelected,
            closeSelectionDialog
        });
        const result = await submit({ ...defaultSubmitParams, selectionResultTagName: 'new-tag' });

        expect(result).toBe(true);
        expect(toast.success).toHaveBeenCalledWith('Sampling created successfully');
        expect(toast.warning).not.toHaveBeenCalled();
        expect(loadTags).toHaveBeenCalled();
        expect(setTagSelected).toHaveBeenCalledWith('tag-abc', true);
        expect(closeSelectionDialog).toHaveBeenCalled();
    });

    it.each([
        [1, 1, 'Sampling created with 1 sample. 1 sample has no embedding and was left out.'],
        [
            12,
            24,
            'Sampling created with 24 samples. 12 samples have no embedding and were left out.'
        ]
    ])(
        'on success with %i samples left out: warns with the counts',
        async (nLeftOut, nSelected, message) => {
            vi.mocked(createSampling).mockResolvedValue(samplingSuccess(nLeftOut, nSelected));
            const { submit } = useSubmitCombinationSelection({ ...defaultHookParams });

            const result = await submit({ ...defaultSubmitParams });

            expect(result).toBe(true);
            expect(toast.warning).toHaveBeenCalledWith(message);
            expect(toast.success).not.toHaveBeenCalled();
        }
    );

    it('sets isSubmitting to true while running and false when done', async () => {
        let resolveApi!: (value: unknown) => void;
        vi.mocked(createSampling).mockReturnValueOnce(
            new Promise((resolve) => {
                resolveApi = resolve;
            }) as never
        );

        const { isSubmitting, submit } = useSubmitCombinationSelection({ ...defaultHookParams });

        expect(get(isSubmitting)).toBe(false);
        const call = submit({
            ...defaultSubmitParams,
            nSamplesToSelect: 5,
            selectionResultTagName: 'tag'
        });
        expect(get(isSubmitting)).toBe(true);

        resolveApi(samplingSuccess());
        expect(await call).toBe(true);
        expect(get(isSubmitting)).toBe(false);
    });

    it('tracks sampling_submitted with filteredSampleCount from params', async () => {
        const filteredSampleCount = writable(42);

        const { submit } = useSubmitCombinationSelection({
            ...defaultHookParams,
            filteredSampleCount
        });
        await submit({ ...defaultSubmitParams });

        expect(mockTrackEvent).toHaveBeenCalledWith(
            'sampling_submitted',
            expect.objectContaining({ filtered_sample_count: 42 })
        );
    });

    it('tracks sampling_triggered with success: true before closing the dialog', async () => {
        const closeSelectionDialog = vi.fn();
        const callOrder: string[] = [];

        mockTrackEvent.mockImplementation((event: string) => {
            if (event === 'sampling_triggered') callOrder.push('track');
        });
        closeSelectionDialog.mockImplementation(() => callOrder.push('close'));

        const { submit } = useSubmitCombinationSelection({
            ...defaultHookParams,
            closeSelectionDialog
        });
        await submit({ ...defaultSubmitParams });

        expect(mockTrackEvent).toHaveBeenCalledWith(
            'sampling_triggered',
            expect.objectContaining({ success: true })
        );
        expect(callOrder).toEqual(['track', 'close']);
    });

    it('concurrent submit guard: second call while submitting returns false immediately', async () => {
        let resolveFirst!: (value: unknown) => void;
        vi.mocked(createSampling).mockReturnValueOnce(
            new Promise((resolve) => {
                resolveFirst = resolve;
            }) as never
        );

        const { submit } = useSubmitCombinationSelection({ ...defaultHookParams });
        const submitParams = {
            ...defaultSubmitParams,
            instances: [
                {
                    id: 'inst-1',
                    type: 'diversity' as const,
                    params: { strength: 1 },
                    isExpanded: true
                }
            ],
            nSamplesToSelect: 5,
            selectionResultTagName: 'tag'
        };

        const firstCall = submit(submitParams);
        const secondResult = await submit(submitParams);

        expect(secondResult).toBe(false);

        resolveFirst(samplingSuccess());
        await firstCall;

        expect(createSampling).toHaveBeenCalledTimes(1);
    });
});
