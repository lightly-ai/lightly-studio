import { QueryClient, type QueryStatus } from '@tanstack/svelte-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { readable, writable, type Writable } from 'svelte/store';
import type { MetadataInfoView } from '$lib/api/lightly_studio_local';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import SamplingCombinationDialog from './SamplingDialogHarness.test.svelte';
import { countSamplingPreselection, getMetadataInfo } from '$lib/api/lightly_studio_local/sdk.gen';

vi.mock('$lib/api/lightly_studio_local/sdk.gen', { spy: true });

type MockTag = {
    tag_id: string;
    name: string;
};

const pageMock = vi.hoisted(() => ({
    params: { collection_id: 'test-collection-id' },
    data: { collection: { sample_type: 'image' as string } }
}));

vi.mock('$app/state', () => ({
    page: pageMock
}));

let tagsStore: Writable<MockTag[]>;
const loadTagsMock = vi.fn();
const setTagSelectedMock = vi.fn();

vi.mock('$lib/hooks/useTags/useTags', () => ({
    useTags: () => ({
        tags: tagsStore,
        isLoading: readable(false),
        error: readable(null),
        loadTags: loadTagsMock,
        setTagSelected: setTagSelectedMock
    })
}));

vi.mock('$lib/hooks/useSamplingDialog/useSamplingDialog', () => ({
    useSamplingDialog: () => ({
        isSamplingDialogOpen: readable(true),
        openSamplingDialog: vi.fn(),
        closeSamplingDialog: vi.fn()
    })
}));

let imageFilterStore: Writable<Record<string, unknown> | null>;
let videoFilterStore: Writable<Record<string, unknown> | null>;
const searchStore = writable<{ queryText: string; embedding: number[] } | undefined>();
let filteredSampleCountStore: Writable<number>;

vi.mock('$lib/hooks/useImageFilters/useImageFilters', () => ({
    useImageFilters: () => ({
        imageFilter: imageFilterStore
    })
}));

vi.mock('$lib/hooks/useVideoFilters/useVideoFilters', () => ({
    useVideoFilters: () => ({
        videoFilter: videoFilterStore
    })
}));

vi.mock('$lib/hooks/useGlobalStorage', () => ({
    useGlobalStorage: () => ({
        textEmbedding: searchStore,
        filteredSampleCount: filteredSampleCountStore
    })
}));

let classesStatus: QueryStatus;
let annotationLabelsData: { annotation_label_name: string }[] = [];

vi.mock('$lib/hooks/useAnnotationLabels/useAnnotationLabels', () => ({
    useAnnotationLabels: () => ({
        status: classesStatus,
        isError: classesStatus === 'error',
        data: annotationLabelsData
    })
}));

let annotationCollectionsData: {
    collection_id: string;
    name: string;
    annotation_types?: string[];
}[] = [];

let sourcesStatus: QueryStatus;
vi.mock('$lib/hooks/useAnnotationCollections/useAnnotationCollections', () => ({
    useAnnotationCollections: () => ({
        status: sourcesStatus,
        data: annotationCollectionsData
    })
}));

let categoricalMetadataData: Record<string, { kind: string; value?: string }[]> | undefined =
    undefined;

vi.mock(
    '$lib/hooks/useCategoricalMetadataDistribution/useCategoricalMetadataDistribution.svelte',
    () => ({
        useCategoricalMetadataDistribution: () => ({
            get data() {
                return categoricalMetadataData;
            }
        })
    })
);

function metadataResponse(fields: MetadataInfoView[]) {
    return {
        data: fields,
        request: new Request('http://localhost'),
        response: new Response()
    };
}

function setMetadataFields(fields: MetadataInfoView[]) {
    vi.mocked(getMetadataInfo).mockResolvedValue(metadataResponse(fields));
}

const submitMock = vi.fn();
let isSubmittingStore: Writable<boolean>;
let loadingMessageStore: Writable<string>;

vi.mock('$lib/hooks/useSubmitCombinationSelection/useSubmitCombinationSelection', () => ({
    useSubmitCombinationSelection: () => ({
        isSubmitting: isSubmittingStore,
        loadingMessage: loadingMessageStore,
        submit: submitMock
    })
}));

describe('SamplingCombinationDialog', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        searchStore.set(undefined);
        Element.prototype.scrollIntoView = vi.fn();
        pageMock.params.collection_id = 'test-collection-id';
        pageMock.data.collection.sample_type = 'image';
        imageFilterStore = writable(null);
        videoFilterStore = writable(null);
        filteredSampleCountStore = writable(0);
        setMetadataFields([]);
        isSubmittingStore = writable(false);
        loadingMessageStore = writable('');
        tagsStore = writable([{ tag_id: 'tag-1', name: 'Query Tag' }]);
        classesStatus = 'success';
        annotationLabelsData = [];
        sourcesStatus = 'success';
        annotationCollectionsData = [];
        categoricalMetadataData = undefined;
        submitMock.mockResolvedValue(undefined);
    });

    it('shows the plural sample count in the header when filteredSampleCount is greater than 1', () => {
        filteredSampleCountStore.set(42);

        render(SamplingCombinationDialog);

        expect(screen.getByText('42 samples')).toBeInTheDocument();
    });

    it('shows the singular sample count in the header when filteredSampleCount is 1', () => {
        filteredSampleCountStore.set(1);

        render(SamplingCombinationDialog);

        expect(screen.getByText('1 sample')).toBeInTheDocument();
    });

    it('shows the count even when no samples match the filters', () => {
        render(SamplingCombinationDialog);

        expect(screen.getByText('0 samples')).toBeInTheDocument();
    });

    it('shows the optional preselected tag field', () => {
        render(SamplingCombinationDialog);

        expect(screen.getByText('Preselected Tag (Optional)')).toBeInTheDocument();
        expect(screen.getByTestId('sampling-preselected-tag-select')).toHaveTextContent(
            'Select a tag'
        );
    });

    it('counts additional samples and rechecks the tag when the filter changes', async () => {
        filteredSampleCountStore.set(48);
        vi.mocked(countSamplingPreselection)
            .mockResolvedValueOnce({ data: { available: 38, outside_filter: 0 } } as never)
            .mockResolvedValueOnce({ data: { available: 39, outside_filter: 1 } } as never);
        render(SamplingCombinationDialog);
        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'extended' }
        });
        const count = screen.getByTestId('sampling-dialog-n-samples-input');
        const submit = screen.getByTestId('sampling-dialog-submit');
        await fireEvent.input(count, { target: { value: '40' } });
        await fireEvent.keyDown(screen.getByTestId('sampling-preselected-tag-select'), {
            key: 'Enter'
        });
        await fireEvent.pointerUp(await screen.findByText('Query Tag'));
        expect(
            await screen.findByTestId('sampling-dialog-not-enough-samples-warning')
        ).toHaveTextContent('38');
        expect(submit).toBeDisabled();
        await fireEvent.input(screen.getByTestId('sampling-dialog-n-samples-percentage-input'), {
            target: { value: '100' }
        });
        expect(count).toHaveValue(38);
        expect(submit).toBeEnabled();

        searchStore.set({ queryText: 'cat', embedding: [1, 0] });
        imageFilterStore.set({ width: { min: 100 } });
        expect(await screen.findByTestId('preselected-tag-ineligible')).toBeVisible();
        expect(countSamplingPreselection).toHaveBeenLastCalledWith(
            expect.objectContaining({ body: expect.objectContaining({ similarity_search: true }) })
        );
        expect(submit).toBeDisabled();
        await fireEvent.submit(submit.closest('form')!);
        expect(submitMock).not.toHaveBeenCalled();
    });

    it('blocks submission while a tag is being checked and after a lookup failure', async () => {
        filteredSampleCountStore.set(48);
        let failLookup!: (error: Error) => void;
        vi.mocked(countSamplingPreselection).mockImplementationOnce(
            () =>
                new Promise<never>((_resolve, reject) => {
                    failLookup = reject;
                })
        );
        render(SamplingCombinationDialog);
        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'extended' }
        });
        const select = screen.getByTestId('sampling-preselected-tag-select');
        await fireEvent.keyDown(select, { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByText('Query Tag'));
        expect(await screen.findByTestId('preselected-tag-loading')).toBeVisible();
        const submit = screen.getByTestId('sampling-dialog-submit');
        expect(submit).toBeDisabled();
        failLookup(new Error('Count unavailable'));
        expect(await screen.findByTestId('preselected-tag-error')).toBeVisible();
        expect(submit).toBeDisabled();
        await fireEvent.keyDown(select, { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByRole('option', { name: 'Query Tag' }));
        expect(submit).toBeEnabled();
    });

    it('submit button is disabled when no strategies have been added', () => {
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        expect(screen.getByTestId('sampling-dialog-submit')).toBeDisabled();
    });

    it('submit button is disabled when strategies are added but tag name is empty', async () => {
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));

        expect(screen.getByTestId('sampling-dialog-submit')).toBeDisabled();
    });

    it('submit button is enabled when a strategy is added and tag name is filled', async () => {
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });

        expect(screen.getByTestId('sampling-dialog-submit')).not.toBeDisabled();
    });

    it.each([
        { invalid: '', valid: 0 },
        { invalid: '-1', valid: 0.0001 }
    ])(
        'blocks distance "$invalid" and submits the corrected distance $valid',
        async ({ invalid, valid }) => {
            filteredSampleCountStore.set(100);
            render(SamplingCombinationDialog);
            await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
            await fireEvent.pointerUp(await screen.findByTestId('add-strategy-deduplication'));
            await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
                target: { value: 'deduplicated' }
            });

            const distance = screen.getByLabelText('Minimum Distance');
            const submit = screen.getByTestId('sampling-dialog-submit');
            expect(submit).toBeEnabled();
            await fireEvent.input(distance, { target: { value: invalid } });
            expect(submit).toBeDisabled();

            await fireEvent.input(distance, { target: { value: String(valid) } });
            expect(distance).toBeValid();
            await fireEvent.click(submit);
            expect(submitMock).toHaveBeenCalledOnce();
            expect(
                submitMock.mock.lastCall?.[0].instances[0].params
                    .stopping_condition_minimum_distance
            ).toBe(valid);
        }
    );

    it('shows no samples warning when filteredSampleCount is 0', () => {
        render(SamplingCombinationDialog);

        expect(screen.getByTestId('sampling-dialog-no-samples-warning')).toBeInTheDocument();
    });

    it('shows not enough samples warning when requested count exceeds available', async () => {
        filteredSampleCountStore.set(5);

        render(SamplingCombinationDialog);

        const input = screen.getByTestId('sampling-dialog-n-samples-input');
        await fireEvent.input(input, { target: { value: '10' } });

        expect(
            screen.getByTestId('sampling-dialog-not-enough-samples-warning')
        ).toBeInTheDocument();
    });

    it('does not show not enough samples warning when filteredSampleCount is 0', async () => {
        render(SamplingCombinationDialog);

        const input = screen.getByTestId('sampling-dialog-n-samples-input');
        await fireEvent.input(input, { target: { value: '100' } });

        expect(
            screen.queryByTestId('sampling-dialog-not-enough-samples-warning')
        ).not.toBeInTheDocument();
    });

    it('submit button is disabled when filteredSampleCount is 0', async () => {
        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });

        expect(screen.getByTestId('sampling-dialog-submit')).toBeDisabled();
    });

    it('submit button is disabled when not enough samples', async () => {
        filteredSampleCountStore.set(5);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });
        await fireEvent.input(screen.getByTestId('sampling-dialog-n-samples-input'), {
            target: { value: '10' }
        });

        expect(screen.getByTestId('sampling-dialog-submit')).toBeDisabled();
    });

    it('calls submit with correct instances, count, tag name, and filter', async () => {
        submitMock.mockResolvedValue(false);
        const imageFilter = { filter_type: 'image', sample_filter: { tag_ids: ['tag-1'] } };
        imageFilterStore.set(imageFilter);
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });
        await fireEvent.input(screen.getByTestId('sampling-dialog-n-samples-input'), {
            target: { value: '25' }
        });
        await fireEvent.click(screen.getByTestId('sampling-dialog-submit'));

        await waitFor(() => {
            expect(submitMock).toHaveBeenCalledWith(
                expect.objectContaining({
                    collectionId: 'test-collection-id',
                    isVideoCollection: false,
                    nSamplesToSelect: 25,
                    selectionResultTagName: 'my-tag',
                    selectionFilter: expect.objectContaining({ filter_type: 'image' }),
                    instances: expect.arrayContaining([
                        expect.objectContaining({ type: 'diversity' })
                    ])
                })
            );
        });
    });

    it('passes video filter for video collections', async () => {
        submitMock.mockResolvedValue(false);
        pageMock.data.collection.sample_type = 'video';
        const videoFilter = { filter_type: 'video', sample_filter: { tag_ids: ['tag-2'] } };
        videoFilterStore.set(videoFilter);
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });
        await fireEvent.click(screen.getByTestId('sampling-dialog-submit'));

        await waitFor(() => {
            expect(submitMock).toHaveBeenCalledWith(
                expect.objectContaining({
                    isVideoCollection: true,
                    selectionFilter: expect.objectContaining({ filter_type: 'video' })
                })
            );
        });
    });

    it('resets the form after successful submission', async () => {
        submitMock.mockResolvedValue(true);
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });
        await fireEvent.click(screen.getByTestId('sampling-dialog-submit'));

        await waitFor(() => {
            expect(screen.getByTestId('sampling-dialog-tag-name-input')).toHaveValue('');
        });
    });

    it('does not reset the form when submission fails', async () => {
        submitMock.mockResolvedValue(false);
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });
        await fireEvent.click(screen.getByTestId('sampling-dialog-submit'));

        await waitFor(() => {
            expect(submitMock).toHaveBeenCalled();
        });
        expect(screen.getByTestId('sampling-dialog-tag-name-input')).toHaveValue('my-tag');
    });

    it('disables both buttons and shows loading message while submitting', () => {
        isSubmittingStore.set(true);
        loadingMessageStore.set('Computing typicality metadata...');

        render(SamplingCombinationDialog);

        expect(screen.getByTestId('sampling-dialog-submit')).toBeDisabled();
        expect(screen.getByTestId('sampling-dialog-submit')).toHaveTextContent(
            'Computing typicality metadata...'
        );
        expect(screen.getByTestId('sampling-dialog-cancel')).toBeDisabled();
    });

    it('passes annotation source collections to the class balancing strategy form', async () => {
        annotationLabelsData = [{ annotation_label_name: 'cat' }];
        annotationCollectionsData = [
            { collection_id: 'col-1', name: 'ground_truth' },
            { collection_id: 'col-2', name: 'predictions' }
        ];
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-class_balancing'));

        await fireEvent.keyDown(screen.getByTestId('annotation-source-trigger'), { key: 'Enter' });

        expect(
            await screen.findByTestId('annotation-source-option-ground_truth')
        ).toBeInTheDocument();
        expect(screen.getByTestId('annotation-source-option-predictions')).toBeInTheDocument();
    });

    it('updates the percentage input when the absolute count is changed', async () => {
        filteredSampleCountStore.set(1000);

        render(SamplingCombinationDialog);

        const absoluteInput = screen.getByTestId('sampling-dialog-n-samples-input');
        await fireEvent.input(absoluteInput, { target: { value: '100' } });

        expect(screen.getByTestId('sampling-dialog-n-samples-percentage-input')).toHaveValue(10);
    });

    it('updates the absolute count when the percentage input is changed', async () => {
        filteredSampleCountStore.set(1000);

        render(SamplingCombinationDialog);

        const percentageInput = screen.getByTestId('sampling-dialog-n-samples-percentage-input');
        await fireEvent.input(percentageInput, { target: { value: '25' } });

        expect(screen.getByTestId('sampling-dialog-n-samples-input')).toHaveValue(250);
    });

    it('rounds the absolute count to the nearest integer when converting from percentage', async () => {
        filteredSampleCountStore.set(1000);

        render(SamplingCombinationDialog);

        const percentageInput = screen.getByTestId('sampling-dialog-n-samples-percentage-input');
        await fireEvent.input(percentageInput, { target: { value: '0.1' } });

        expect(screen.getByTestId('sampling-dialog-n-samples-input')).toHaveValue(1);
    });

    it('submits the resolved absolute count after editing the percentage', async () => {
        submitMock.mockResolvedValue(false);
        filteredSampleCountStore.set(1000);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });
        await fireEvent.input(screen.getByTestId('sampling-dialog-n-samples-percentage-input'), {
            target: { value: '10' }
        });
        await fireEvent.click(screen.getByTestId('sampling-dialog-submit'));

        await waitFor(() => {
            expect(submitMock).toHaveBeenCalledWith(
                expect.objectContaining({ nSamplesToSelect: 100 })
            );
        });
    });

    it('shows Creating... on the submit button when submitting without a loading message', () => {
        isSubmittingStore.set(true);

        render(SamplingCombinationDialog);

        expect(screen.getByTestId('sampling-dialog-submit')).toHaveTextContent('Creating...');
    });

    it.each([
        ['pending', /Loading annotation sources/],
        ['error', /Could not load annotation sources/]
    ] as const)(
        'explains why subpart diversity is disabled when sources are %s',
        async (status, reason) => {
            sourcesStatus = status;
            render(SamplingCombinationDialog);
            await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
            expect(
                await screen.findByTestId('add-strategy-subpart_diversity')
            ).toHaveAccessibleDescription(reason);
        }
    );

    it('duplicates a typicality strategy and removes the copy independently', async () => {
        filteredSampleCountStore.set(100);
        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-typicality'));
        await fireEvent.click(await screen.findByRole('button', { name: 'Duplicate strategy' }));

        const removeButtons = screen.getAllByRole('button', { name: 'Remove strategy' });
        expect(removeButtons).toHaveLength(2);
        await fireEvent.click(removeButtons[1]);
        expect(removeButtons[0]).toBeInTheDocument();
        expect(removeButtons[1]).not.toBeInTheDocument();
    });

    it('disables the duplicate button on a diversity strategy card', async () => {
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));

        const duplicateButton = await screen.findByTestId(/strategy-card-duplicate-/);
        expect(duplicateButton).toBeDisabled();
    });

    it('disables diversity in the add strategy menu after one diversity strategy has been added', async () => {
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-diversity'));

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });

        expect(await screen.findByTestId('add-strategy-diversity')).toHaveAttribute(
            'data-disabled'
        );
    });

    it('enables categorical balancing after loading a collection with only categorical fields', async () => {
        setMetadataFields([{ name: 'weather', type: 'string' }]);
        render(SamplingCombinationDialog);
        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await waitFor(() =>
            expect(screen.getByTestId('add-strategy-metadata_balancing')).not.toHaveAttribute(
                'data-disabled'
            )
        );
        expect(screen.getByTestId('add-strategy-metadata_weighting')).toHaveAccessibleDescription(
            /No numeric metadata fields found/
        );
    });

    it('offers only the next collection’s fields after switching collections', async () => {
        const client = new QueryClient();
        setMetadataFields([{ name: 'confidence', type: 'float' }]);
        const first = render(SamplingCombinationDialog, { client });
        const openMenu = () =>
            fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        const weighting = () => screen.getByTestId('add-strategy-metadata_weighting');
        await openMenu();
        await waitFor(() => expect(weighting()).not.toHaveAttribute('data-disabled'));
        await first.unmount();

        pageMock.params.collection_id = 'next-collection';
        const pending = Promise.withResolvers<ReturnType<typeof metadataResponse>>();
        vi.mocked(getMetadataInfo).mockReturnValueOnce(pending.promise);
        render(SamplingCombinationDialog, { client });
        await openMenu();
        expect(weighting()).toHaveAttribute('data-disabled');
        expect(weighting()).toHaveAccessibleDescription(/Loading metadata fields/);
        pending.resolve(metadataResponse([{ name: 'sharpness', type: 'float' }]));
        await waitFor(() => expect(weighting()).not.toHaveAttribute('data-disabled'));
        await fireEvent.pointerUp(weighting());
        await fireEvent.keyDown(screen.getByTestId('strategy-metadata-key-input'), {
            key: 'Enter'
        });
        expect(await screen.findByRole('option', { name: 'sharpness' })).toBeVisible();
        expect(screen.queryByRole('option', { name: 'confidence' })).toBeNull();
    });

    it('explains why field-based strategies are unavailable after a metadata request fails', async () => {
        vi.mocked(getMetadataInfo).mockRejectedValueOnce(new Error('offline'));
        render(SamplingCombinationDialog);
        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await waitFor(() =>
            expect(
                screen.getByTestId('add-strategy-metadata_weighting')
            ).toHaveAccessibleDescription(/Could not load metadata fields/)
        );
        expect(screen.getByTestId('add-strategy-metadata_balancing')).toHaveAccessibleDescription(
            /Could not load metadata fields/
        );
    });

    it.each([
        ['pending', 'Loading annotation classes'],
        ['error', 'Could not load annotation classes']
    ] as const)(
        'explains why class balancing is unavailable when the classes request is %s',
        async (status, reason) => {
            classesStatus = status;
            render(SamplingCombinationDialog);
            await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
            const option = await screen.findByTestId('add-strategy-class_balancing');
            expect(option).toHaveAttribute('data-disabled');
            expect(option).toHaveAccessibleDescription(expect.stringContaining(reason));
        }
    );

    it('renders the metadata key selector when numeric fields are available and metadata weighting is added', async () => {
        setMetadataFields([
            { name: 'sharpness', type: 'float' },
            { name: 'brightness', type: 'integer' }
        ]);
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-metadata_weighting'));

        expect(await screen.findByTestId('strategy-metadata-key-input')).toBeInTheDocument();
    });

    it('submit button remains disabled when metadata weighting strategy has no key selected', async () => {
        setMetadataFields([{ name: 'sharpness', type: 'float' }]);
        filteredSampleCountStore.set(100);

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-metadata_weighting'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });

        expect(screen.getByTestId('sampling-dialog-submit')).toBeDisabled();
    });

    it('can add a subpart diversity strategy and submit the correct API payload', async () => {
        submitMock.mockResolvedValue(false);
        filteredSampleCountStore.set(100);
        annotationCollectionsData = [
            {
                collection_id: 'col-1',
                name: 'ground_truth',
                annotation_types: ['object_detection']
            }
        ];

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-subpart_diversity'));
        await fireEvent.input(screen.getByTestId('sampling-dialog-tag-name-input'), {
            target: { value: 'my-tag' }
        });
        await fireEvent.click(screen.getByTestId('sampling-dialog-submit'));

        await waitFor(() => {
            expect(submitMock).toHaveBeenCalledWith(
                expect.objectContaining({
                    instances: expect.arrayContaining([
                        expect.objectContaining({ type: 'subpart_diversity' })
                    ])
                })
            );
        });
    });

    it('disables subpart diversity in the add strategy menu after one has been added', async () => {
        filteredSampleCountStore.set(100);
        annotationCollectionsData = [
            {
                collection_id: 'col-1',
                name: 'ground_truth',
                annotation_types: ['object_detection']
            }
        ];

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-subpart_diversity'));

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });

        expect(await screen.findByTestId('add-strategy-subpart_diversity')).toHaveAttribute(
            'data-disabled'
        );
    });

    it('disables the duplicate button on a subpart diversity strategy card', async () => {
        filteredSampleCountStore.set(100);
        annotationCollectionsData = [
            {
                collection_id: 'col-1',
                name: 'ground_truth',
                annotation_types: ['object_detection']
            }
        ];

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });
        await fireEvent.pointerUp(await screen.findByTestId('add-strategy-subpart_diversity'));

        const duplicateButton = await screen.findByTestId(/strategy-card-duplicate-/);
        expect(duplicateButton).toBeDisabled();
    });

    it('disables subpart diversity in the add strategy menu for video collections', async () => {
        pageMock.data.collection.sample_type = 'video';

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });

        expect(await screen.findByTestId('add-strategy-subpart_diversity')).toHaveAttribute(
            'data-disabled'
        );
    });

    it('disables subpart diversity in the add strategy menu for video_frame collections', async () => {
        pageMock.data.collection.sample_type = 'video_frame';

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });

        expect(await screen.findByTestId('add-strategy-subpart_diversity')).toHaveAttribute(
            'data-disabled'
        );
    });

    it('disables class balancing in the add strategy menu for sequence collections', async () => {
        pageMock.data.collection.sample_type = 'sequence';
        annotationLabelsData = [{ annotation_label_name: 'car' }];

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });

        expect(await screen.findByTestId('add-strategy-class_balancing')).toHaveAttribute(
            'data-disabled'
        );
    });

    it('disables subpart diversity when no croppable annotation sources exist', async () => {
        annotationCollectionsData = [];

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });

        expect(await screen.findByTestId('add-strategy-subpart_diversity')).toHaveAttribute(
            'data-disabled'
        );
    });

    it('enables subpart diversity when a segmentation annotation collection exists', async () => {
        annotationCollectionsData = [
            {
                collection_id: 'col-1',
                name: 'masks',
                annotation_types: ['segmentation_mask']
            }
        ];

        render(SamplingCombinationDialog);

        await fireEvent.keyDown(screen.getByTestId('add-strategy-button'), { key: 'Enter' });

        expect(await screen.findByTestId('add-strategy-subpart_diversity')).not.toHaveAttribute(
            'data-disabled'
        );
    });
});
